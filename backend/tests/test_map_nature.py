"""Nature provider boundaries, concurrency and data minimisation. Offline tests."""

import json
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from atlas.maps.context import (
    nature,
    nature_detail,
    nature_overview,
    nature_raster,
    nature_source,
)


@pytest.fixture(autouse=True)
def reset(monkeypatch, tmp_path):
    monkeypatch.setattr(nature_source, "SNAPSHOT_DIR", tmp_path)
    nature_overview._POINT_INDEXES.clear()
    nature._CACHE.clear()
    nature._FLIGHTS.clear()
    nature_overview.POINTS.clear()
    nature_overview.FETCHED_AT.clear()
    nature_overview._REFRESHING.clear()
    nature_overview._RETRY_AFTER.clear()
    nature_raster._SNAPSHOTS.clear()
    nature_raster._REFRESHING.clear()
    nature_raster._RETRY_AFTER.clear()
    nature_detail._CACHE.clear()
    nature_detail._FLIGHTS.clear()
    nature_detail._RETRY_AFTER.clear()


def client():
    app = FastAPI()
    app.include_router(nature.router)
    return TestClient(app)


def test_unlisted_layers_and_invalid_requests_never_fetch(monkeypatch):
    monkeypatch.setattr(nature_source, "download", lambda _: pytest.fail("unexpected fetch"))
    c = client()
    for path in (
        "species/inspect?lng=24&lat=57",
        "habitats/16/1/1.png",
        "protectedAreas/3/1/1.png",
        "notableTrees/13/-1/1.png",
        "notableTrees/19/1/1.png",
        "notableTrees/13/8192/1.png",
    ):
        assert c.get("/api/v1/map/nature/" + path).status_code in (400, 404)
    for query in ("lng=NaN&lat=57", "lng=24&lat=90", "lng=0&lat=57"):
        assert c.get("/api/v1/map/nature/notableTrees/inspect?" + query).status_code == 422


def test_outside_latvia_is_transparent_without_download(monkeypatch):
    monkeypatch.setattr(nature_source, "download", lambda _: pytest.fail("unexpected fetch"))
    image = Image.open(BytesIO(nature._tile("protectedAreas", 8, 0, 0)))
    assert image.getchannel("A").getbbox() is None


def test_fixed_tile_provider_requests_explicit_mercator_and_only_selected_layer(monkeypatch):
    out = BytesIO()
    Image.new("RGBA", (512, 512), (0, 100, 0, 255)).save(out, "PNG")
    requests = []
    monkeypatch.setattr(
        nature_source, "download", lambda url: requests.append(url) or out.getvalue()
    )
    z = 16
    x = int((24.1 + 180) / 360 * 2**z)
    y = int((1 - math.asinh(math.tan(math.radians(57))) / math.pi) / 2 * 2**z)
    image = Image.open(BytesIO(nature._tile("natureMonuments", z, x, y)))
    assert image.size == (256, 256) and image.getpixel((0, 0)) == (0, 100, 0, 255)
    url = urlparse(requests[0])
    params = parse_qs(url.query)
    assert url.netloc == "ozols.gov.lv"
    assert params["layers"] == ["show:5"]
    assert params["bboxSR"] == params["imageSR"] == ["3857"]
    assert params["size"] == ["512,512"]


def test_provider_error_is_not_a_cached_blank_tile(monkeypatch):
    monkeypatch.setattr(nature_source, "download", lambda _: b'{"error":{"message":"unavailable"}}')
    c = client()
    assert c.get("/api/v1/map/nature/protectedAreas/8/145/78.png").status_code == 502
    assert not nature._CACHE


def test_inspection_omits_sensitive_unknown_fields_and_zero_measurements(monkeypatch):
    requests = []
    payload = {
        "features": [
            {
                "attributes": {
                    "OBJECTID": 8,
                    "LOCALNAME": "Public park oak",
                    "SPECIES_LV": "Ozols",
                    "HEIGHT": 0,
                    "CIRCUMF_1_3": 3.75,
                    "OWNER": "Private name",
                    "MANAG_NECES": "Not requested",
                    "geometry": {"x": 24},
                }
            }
        ]
    }
    monkeypatch.setattr(
        nature_source, "download", lambda url: requests.append(url) or json.dumps(payload).encode()
    )
    result = json.loads(nature._inspection("notableTrees", 24.5, 57.4))
    assert result["items"][0]["title"] == "Public park oak"
    assert [f["value"] for f in result["items"][0]["facts"]] == ["Ozols", "3.75 m"]
    assert "Private name" not in json.dumps(result)
    params = parse_qs(urlparse(requests[0]).query)
    assert params["returnGeometry"] == ["false"]
    assert params["resultRecordCount"] == ["7"]
    assert "*" not in params["outFields"][0]
    assert params["inSR"] == ["3857"]


def test_inspection_limits_results_and_reports_truncation(monkeypatch):
    monkeypatch.setattr(
        nature_source,
        "download",
        lambda _: json.dumps(
            {"features": [{"attributes": {"OBJECTID": i, "NAME": "Site"}} for i in range(7)]}
        ).encode(),
    )
    result = json.loads(nature._inspection("protectedAreas", 24, 57))
    assert len(result["items"]) == 6 and result["limited"] is True


def test_duplicate_concurrent_requests_singleflight_and_cache():
    calls = []

    def load():
        calls.append(1)
        time.sleep(0.05)
        return b"valid"

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(lambda _: nature._cached("same", load), range(12)))
    assert results == [b"valid"] * 12
    assert len(calls) == 1
    assert nature._cached("same", lambda: pytest.fail("should be cached")) == b"valid"


def test_failed_requests_are_retryable():
    with pytest.raises(ValueError):
        nature._cached("same", lambda: (_ for _ in ()).throw(ValueError("upstream")))
    assert not nature._FLIGHTS and not nature._CACHE
    assert nature._cached("same", lambda: b"recovered") == b"recovered"


def test_cache_byte_limit_and_expiry(monkeypatch):
    monkeypatch.setattr(nature._CACHE, "max_bytes", 6)
    nature._cached("a", lambda: b"aaaa")
    nature._cached("b", lambda: b"bbbb")
    assert list(nature._CACHE) == ["b"]
    nature._CACHE["b"] = (time.monotonic() - 1, b"old")
    assert nature._cached("b", lambda: b"new") == b"new"


def test_redirects_are_rejected():
    from urllib.request import HTTPRedirectHandler

    handler = next(h for h in nature_source._HTTP.handlers if isinstance(h, HTTPRedirectHandler))
    with pytest.raises(ValueError):
        handler.redirect_request(None, None, 302, "", {}, "https://untrusted.example")


def test_national_overview_is_cached_paginated_and_geometry_only(monkeypatch):
    urls = []

    def download(url):
        urls.append(url)
        offset = int(parse_qs(urlparse(url).query)["resultOffset"][0])
        features = [
            {
                "attributes": {"OBJECTID": offset + i + 1},
                "geometry": {"x": 2680000 + i, "y": 7760000},
            }
            for i in range(3000 if offset == 0 else 1)
        ]
        return json.dumps({"features": features, "exceededTransferLimit": offset == 0}).encode()

    monkeypatch.setattr(nature_source, "download", download)
    data = nature._tile("notableTrees", 6, 36, 19)
    assert Image.open(BytesIO(data)).getchannel("A").getbbox()
    assert len(nature_overview.overview_points("notableTrees")) == 3001
    assert len(urls) == 2
    params = parse_qs(urlparse(urls[1]).query)
    assert params["resultOffset"] == ["3000"]
    assert params["outFields"] == ["OBJECTID"]
    assert params["outSR"] == ["3857"]
    assert "geometryPrecision" not in params
    assert "maxAllowableOffset" not in params
    assert "/7/query?" in urls[1]


def test_overview_polygon_marker_uses_generalized_geometry():
    assert nature_overview._representative_point(
        {
            "rings": [
                [[2600000, 7600000], [2600020, 7600000], [2600020, 7600010], [2600000, 7600000]]
            ]
        }
    ) == (2600010, 7600005)
    for geometry in ({"x": float("nan"), "y": 7760000}, {"x": 0, "y": 0}, {"rings": []}):
        with pytest.raises(ValueError):
            nature_overview._representative_point(geometry)


def test_incomplete_overview_does_not_cache_partial_points(monkeypatch):
    monkeypatch.setattr(
        nature_source,
        "download",
        lambda _: json.dumps({"features": [], "exceededTransferLimit": True}).encode(),
    )
    with pytest.raises(ValueError):
        nature_overview.overview_points("notableTrees")
    assert not nature_overview.POINTS


def test_overview_invalid_duplicate_pagination_is_rejected(monkeypatch):
    feature = {"attributes": {"OBJECTID": 1}, "geometry": {"x": 2680000, "y": 7760000}}
    monkeypatch.setattr(
        nature_source,
        "download",
        lambda _: json.dumps({"features": [feature], "exceededTransferLimit": True}).encode(),
    )
    with pytest.raises(ValueError, match="pagination"):
        nature_overview.overview_points("notableTrees")
    assert not nature_overview.POINTS


def test_national_zoom_route_returns_overview_without_official_export(monkeypatch):
    monkeypatch.setattr(nature_overview, "overview_points", lambda _: ((2680000, 7760000),))
    monkeypatch.setattr(nature_source, "download", lambda _: pytest.fail("no suppressed export"))
    response = client().get("/api/v1/map/nature/notableTrees/4/9/4.png")
    assert response.status_code == 200
    assert Image.open(BytesIO(response.content)).getchannel("A").getbbox()


def test_neighbouring_overview_tiles_share_one_snapshot(monkeypatch):
    calls = []

    def download(url):
        calls.append(url)
        time.sleep(0.02)
        return json.dumps(
            {
                "features": [
                    {"attributes": {"OBJECTID": 1}, "geometry": {"x": 2680000, "y": 7760000}}
                ]
            }
        ).encode()

    monkeypatch.setattr(nature_source, "download", download)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(lambda _: nature_overview.overview_points("notableTrees"), range(8))
        )
    assert all(result == ((2680000, 7760000),) for result in results)
    assert len(calls) == 1


def test_overview_does_not_compete_for_detail_export_slots(monkeypatch):
    monkeypatch.setattr(nature_overview, "overview_points", lambda _: ((2680000, 7760000),))
    for _ in range(6):
        assert nature._SLOTS.acquire(blocking=False)
    try:
        response = client().get("/api/v1/map/nature/notableTrees/4/9/4.png")
        assert response.status_code == 200
    finally:
        for _ in range(6):
            nature._SLOTS.release()


def test_exact_tree_snapshot_serves_detail_and_survives_memory_clear(monkeypatch):
    point = (2680000.123456, 7760000.654321)
    urls = []
    monkeypatch.setattr(
        nature_source,
        "download",
        lambda url: (
            urls.append(url)
            or json.dumps(
                {
                    "features": [
                        {"attributes": {"OBJECTID": 1}, "geometry": {"x": point[0], "y": point[1]}}
                    ]
                }
            ).encode()
        ),
    )
    assert nature_overview.overview_points("notableTrees") == (point,)
    nature_overview.POINTS.clear()
    monkeypatch.setattr(
        nature_source, "download", lambda _: pytest.fail("cached snapshot must not refetch")
    )
    z = 17
    x = int((point[0] + 20037508.342789244) / 40075016.68557849 * 2**z)
    y = int((20037508.342789244 - point[1]) / 40075016.68557849 * 2**z)
    response = client().get(f"/api/v1/map/nature/notableTrees/{z}/{x}/{y}.png")
    assert response.status_code == 200
    assert Image.open(BytesIO(response.content)).getchannel("A").getbbox()
    assert nature_overview.overview_points("notableTrees") == (point,)
    assert len(urls) == 1 and "/7/query?" in urls[0]


def test_invalid_disk_snapshot_is_not_used():
    nature_source.SNAPSHOT_DIR.mkdir(exist_ok=True)
    path = nature_source.SNAPSHOT_DIR / "notableTrees-v2.json"
    for raw in (
        {"fetched_at": time.time(), "points": [[float("nan"), 7760000]]},
        {"fetched_at": time.time(), "points": [[0, 0]]},
    ):
        path.write_text(json.dumps(raw))
        assert nature_overview._read_point_snapshot("notableTrees") is None


def test_tree_detail_does_not_compete_for_official_export_slots(monkeypatch):
    monkeypatch.setattr(nature_overview, "overview_points", lambda _: ((2680000, 7760000),))
    for _ in range(6):
        assert nature._SLOTS.acquire(blocking=False)
    try:
        assert client().get("/api/v1/map/nature/notableTrees/16/37155/20220.png").status_code == 200
    finally:
        for _ in range(6):
            nature._SLOTS.release()


def test_tree_detail_never_substitutes_polygon_centres(monkeypatch):
    feature = {
        "attributes": {"OBJECTID": 1},
        "geometry": {
            "rings": [
                [[2600000, 7600000], [2600020, 7600000], [2600020, 7600010], [2600000, 7600000]]
            ]
        },
    }
    monkeypatch.setattr(
        nature_source, "download", lambda _: json.dumps({"features": [feature]}).encode()
    )
    with pytest.raises(ValueError, match="exact point"):
        nature_overview.overview_points("notableTrees")
    assert not nature_overview.POINTS


@pytest.mark.parametrize("kind", nature_source.LAYERS)
def test_each_nature_snapshot_survives_restart_and_preserves_representation(kind, monkeypatch):
    point = (2680000.1, 7760000.2)
    nature_overview._write_point_snapshot(kind, (point,))
    monkeypatch.setattr(
        nature_source, "download", lambda _: pytest.fail("restart must not download")
    )
    assert nature_overview.overview_points(kind) == (point,)
    assert nature_overview.overview_status(kind)["representation"] == (
        "exact-points" if kind == "notableTrees" else "overview-centres"
    )


def test_expired_nature_snapshot_returns_immediately_while_one_refresh_runs(monkeypatch):
    old = (2680000, 7760000)
    new = (2680001, 7760001)
    nature_overview._write_point_snapshot("notableTrees", (old,), time.time() - 7200)
    entered = threading.Event()
    release = threading.Event()
    calls = []

    def fetch(url):
        calls.append(url)
        entered.set()
        release.wait(2)
        return json.dumps(
            {"features": [{"attributes": {"OBJECTID": 1}, "geometry": {"x": new[0], "y": new[1]}}]}
        ).encode()

    monkeypatch.setattr(nature_source, "download", fetch)
    start = time.perf_counter()
    assert nature_overview.overview_points("notableTrees") == (old,)
    assert time.perf_counter() - start < 0.15
    assert entered.wait(1)
    for _ in range(5):
        assert nature_overview.overview_points("notableTrees") == (old,)
    assert len(calls) == 1 and nature_overview.overview_status("notableTrees")["stale"]
    release.set()
    for _ in range(100):
        if "notableTrees" not in nature_overview._REFRESHING:
            break
        time.sleep(0.005)
    assert nature_overview.overview_points("notableTrees") == (new,)
    assert not nature_overview.overview_status("notableTrees")["stale"]


def test_failed_nature_refresh_keeps_old_complete_disk(monkeypatch):
    old = (2680000, 7760000)
    nature_overview._write_point_snapshot("protectedAreas", (old,), time.time() - 7200)
    before = (nature_source.SNAPSHOT_DIR / "protectedAreas-v3.json").read_bytes()
    monkeypatch.setattr(nature_source, "download", lambda _: b'{"error":{"message":"offline"}}')
    assert nature_overview.overview_points("protectedAreas") == (old,)
    for _ in range(100):
        if "protectedAreas" not in nature_overview._REFRESHING:
            break
        time.sleep(0.005)
    assert nature_overview.overview_points("protectedAreas") == (old,)
    assert nature_overview.overview_status("protectedAreas")["stale"]
    assert (nature_source.SNAPSHOT_DIR / "protectedAreas-v3.json").read_bytes() == before


def test_polygon_snapshot_cannot_claim_exact_tree_coordinates(monkeypatch):
    nature_overview._write_point_snapshot("notableTrees", ((2680000, 7760000),))
    path = nature_source.SNAPSHOT_DIR / "notableTrees-v3.json"
    raw = json.loads(path.read_text())
    raw["representation"] = "overview-centres"
    path.write_text(json.dumps(raw))
    assert nature_overview._read_point_snapshot("notableTrees") is None


def test_protected_boundaries_prebuilt_exact_grid_not_overview_centres(monkeypatch):
    calls = []

    def atlas(url):
        calls.append(url)
        params = parse_qs(urlparse(url).query)
        width, height = map(int, params["size"][0].split(","))
        image = Image.new("RGBA", (width, height), (12, 60, 30, 123))
        image.putpixel((256, 256), (255, 1, 2, 200))
        buffer = BytesIO()
        image.save(buffer, "PNG")
        return buffer.getvalue()

    monkeypatch.setattr(nature_source, "download", atlas)
    meta = nature_raster.prepare_protected_raster()
    assert meta["tileCount"] == 35 and len(calls) == 1
    params = parse_qs(urlparse(calls[0]).query)
    assert params["layers"] == ["show:4"] and params["bboxSR"] == params["imageSR"] == ["3857"]
    monkeypatch.setattr(
        nature_source, "download", lambda _: pytest.fail("prepared boundaries must not fetch")
    )
    monkeypatch.setattr(
        nature_overview,
        "overview_points",
        lambda _: pytest.fail("must use boundaries, not centres"),
    )
    nature_raster._SNAPSHOTS.clear()
    data = nature._tile("protectedAreas", 8, meta["minX"] + 1, meta["minY"] + 1)
    tile = Image.open(BytesIO(data))
    assert tile.size == (256, 256) and tile.getpixel((0, 0)) == (255, 1, 2, 200)


def test_failed_boundary_refresh_preserves_last_complete_atlas(monkeypatch):
    def atlas(url):
        width, height = map(int, parse_qs(urlparse(url).query)["size"][0].split(","))
        out = BytesIO()
        Image.new("RGBA", (width, height), (0, 100, 0, 100)).save(out, "PNG")
        return out.getvalue()

    monkeypatch.setattr(nature_source, "download", atlas)
    meta = nature_raster.prepare_protected_raster()
    before = (nature_source.SNAPSHOT_DIR / "protectedAreas-z8-v1.json").read_bytes()
    monkeypatch.setattr(nature_source, "download", lambda _: b'{"error":"offline"}')
    with pytest.raises(OSError):
        nature_raster.prepare_protected_raster()
    assert (nature_source.SNAPSHOT_DIR / "protectedAreas-z8-v1.json").read_bytes() == before
    assert nature_raster.raster_tile("protectedAreas", 8, meta["minX"], meta["minY"])


def detail_image():
    from PIL import ImageDraw

    image = Image.new("RGBA", (512, 512))
    draw = ImageDraw.Draw(image)
    colors = ((10, 20, 30, 255), (40, 50, 60, 255), (70, 80, 90, 255), (100, 110, 120, 255))
    for i, color in enumerate(colors):
        x = (i % 2) * 256
        y = (i // 2) * 256
        draw.rectangle((x, y, x + 255, y + 255), fill=color)
    out = BytesIO()
    image.save(out, "PNG")
    return out.getvalue(), colors


def test_concurrent_detail_tiles_share_one_native_metatile(monkeypatch):
    data, colors = detail_image()
    calls = []

    def download(url):
        calls.append(url)
        time.sleep(0.04)
        return data

    monkeypatch.setattr(nature_source, "download", download)
    x, y = 37154, 20220
    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(
            pool.map(
                lambda i: nature._tile("natureMonuments", 16, x + i % 2, y + (i // 2) % 2),
                range(12),
            )
        )
    assert len(calls) == 1
    for i, result in enumerate(results):
        image = Image.open(BytesIO(result))
        assert image.size == (256, 256) and image.getpixel((0, 0)) == colors[i % 4]
    params = parse_qs(urlparse(calls[0]).query)
    nw = nature._bounds(16, x, y)
    se = nature._bounds(16, x + 1, y + 1)
    assert tuple(map(float, params["bbox"][0].split(","))) == (nw[0], se[1], se[2], nw[3])
    assert params["size"] == ["512,512"]


def test_detail_snapshot_survives_restart_without_remote_export(monkeypatch):
    data, _ = detail_image()
    monkeypatch.setattr(nature_source, "download", lambda _: data)
    first = nature._tile("protectedAreas", 16, 37154, 20220)
    nature_detail._CACHE.clear()
    nature._CACHE.clear()
    monkeypatch.setattr(
        nature_source, "download", lambda _: pytest.fail("restart must use native disk cache")
    )
    assert nature._tile("protectedAreas", 16, 37154, 20220) == first


def test_stale_detail_is_immediate_and_refresh_failure_preserves_it(monkeypatch):
    data, _ = detail_image()
    key = nature_detail._tile_key("protectedAreas", 16, 37154, 20220)
    fetched = time.time() - 7200
    nature_detail._write_disk(key, fetched, data)
    entered = threading.Event()
    release = threading.Event()
    calls = []

    def fail(url):
        calls.append(url)
        entered.set()
        release.wait(2)
        raise OSError("offline")

    monkeypatch.setattr(nature_source, "download", fail)
    start = time.perf_counter()
    response = nature.nature_tile("protectedAreas", 16, 37154, 20220)
    assert time.perf_counter() - start < 0.15 and entered.wait(1)
    assert response.headers["x-data-stale"] == "true"
    assert response.headers["x-data-fetched-at"] == str(fetched)
    for dx, dy in ((1, 0), (0, 1), (1, 1)):
        assert nature._tile("protectedAreas", 16, 37154 + dx, 20220 + dy)
    assert len(calls) == 1
    release.set()
    for _ in range(100):
        if not nature_detail._FLIGHTS:
            break
        time.sleep(0.005)
    assert nature_detail._read_disk(key) == (fetched, data)
    assert nature_detail.metatile("protectedAreas", 16, 37154, 20220) == (fetched, data)
    assert len(calls) == 1


def test_failed_or_wrong_size_detail_is_not_persisted(monkeypatch):
    wrong = BytesIO()
    Image.new("RGBA", (256, 256)).save(wrong, "PNG")
    monkeypatch.setattr(nature_source, "download", lambda _: wrong.getvalue())
    with pytest.raises(ValueError, match="Invalid native"):
        nature_detail.metatile("protectedAreas", 16, 37154, 20220)
    assert not nature_detail._CACHE
    assert (
        nature_detail._read_disk(nature_detail._tile_key("protectedAreas", 16, 37154, 20220))
        is None
    )
    assert not nature_detail._FLIGHTS


def test_detail_disk_cache_bound_evicts_oldest(monkeypatch):
    data, _ = detail_image()
    monkeypatch.setattr(nature_detail, "_DISK_ROWS", 2)
    now = time.time()
    for i in range(3):
        nature_detail._write_disk(f"fixture-{i}", now - 3 + i, data)
    assert nature_detail._read_disk("fixture-0") is None
    assert nature_detail._read_disk("fixture-1") and nature_detail._read_disk("fixture-2")


def test_many_waiting_detail_requests_leave_local_tiles_responsive(monkeypatch):
    import asyncio

    data, _ = detail_image()
    release = threading.Event()
    entered = []
    guard = threading.Lock()

    def download(url):
        with guard:
            entered.append(url)
        release.wait(3)
        return data

    monkeypatch.setattr(nature_source, "download", download)
    nature_overview.POINTS["notableTrees"] = (time.monotonic() + 3600, ((2680000, 7760000),))
    nature_overview.FETCHED_AT["notableTrees"] = time.time()

    async def check():
        tasks = [
            asyncio.create_task(
                nature.nature_tile_route("protectedAreas", 16, 37154 + 2 * (i % 4), 20220)
            )
            for i in range(40)
        ]
        try:
            for _ in range(100):
                if len(entered) == 4:
                    break
                await asyncio.sleep(0.005)
            assert len(entered) == 4
            start = time.perf_counter()
            local = await asyncio.wait_for(nature.nature_tile_route("notableTrees", 6, 36, 19), 0.2)
            assert local.status_code == 200 and time.perf_counter() - start < 0.2
            tasks[0].cancel()
        finally:
            release.set()
            results = await asyncio.gather(*tasks, return_exceptions=True)
        assert isinstance(results[0], asyncio.CancelledError)
        assert all(getattr(result, "status_code", None) == 200 for result in results[1:])
        assert len(entered) == 4

    asyncio.run(check())
