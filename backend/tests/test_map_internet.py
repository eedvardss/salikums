import math
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from atlas.maps.context import internet

SCHEDULE_DETAIL = internet._schedule_detail


def coordinate():
    z = 12
    return (
        z,
        int((24.1052 + 180) / 360 * 2**z),
        int((1 - math.asinh(math.tan(math.radians(56.9496))) / math.pi) / 2 * 2**z),
    )


def png(size=(256, 256)):
    out = BytesIO()
    Image.new("RGBA", size, (12, 123, 34, 180)).save(out, "PNG")
    return out.getvalue()


@pytest.fixture(autouse=True)
def local_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(internet, "ROOT", tmp_path)
    monkeypatch.setattr(internet, "overview_ready", lambda kind: kind in internet.GRID_KINDS)
    monkeypatch.setattr(internet, "_schedule_detail", lambda key: None)
    with internet._LOCK:
        internet._CACHE.clear()
        internet._LEGEND_CACHE.clear()
    yield
    with internet._LOCK:
        internet._CACHE.clear()
        internet._LEGEND_CACHE.clear()


def test_request_is_public_group_with_mercator_axis_order():
    bounds = internet.tile_bounds(*coordinate())
    url = urlsplit(internet.tile_url("internetCoverage", bounds))
    q = parse_qs(url.query)
    assert url.scheme == "https" and url.netloc == "www.platjoslaskarte.lv"
    assert q["LAYERS"] == ["ppgis:best_connections_public"]
    assert q["CRS"] == ["EPSG:3857"]
    assert list(map(float, q["BBOX"][0].split(","))) == list(bounds)
    assert bounds[0] < bounds[2] and bounds[1] < bounds[3]
    assert 2600000 < bounds[0] < 2800000 and 7700000 < bounds[1] < 7900000
    assert q["EXCEPTIONS"] == ["XML"]


def test_rejects_error_documents_and_wrong_dimensions():
    for data in [
        b"<ServiceException>upstream error</ServiceException>",
        png((512, 512)),
        b"x" * (internet.MAX_BYTES + 1),
    ]:
        with pytest.raises((OSError, ValueError)):
            internet._validate(data)


def test_tile_reuses_valid_disk_cache_after_memory_clear(monkeypatch):
    body = png()
    calls = []
    monkeypatch.setattr(internet, "_fetch", lambda *args: calls.append(args) or body)
    first = internet.get_tile("internetCoverage", *coordinate())
    with internet._LOCK:
        internet._CACHE.clear()
        internet._LEGEND_CACHE.clear()
    assert internet.get_tile("internetCoverage", *coordinate())[0] == first[0] == body
    assert len(calls) == 1


def test_upstream_failure_is_not_cached_as_empty(monkeypatch):
    monkeypatch.setattr(
        internet, "_fetch", lambda *args: (_ for _ in ()).throw(OSError("temporary outage"))
    )
    with pytest.raises(HTTPException) as caught:
        internet.get_tile("internetCoverage", *coordinate())
    assert caught.value.status_code == 502
    assert not list(internet.ROOT.rglob("*.png"))
    assert not internet._CACHE


def test_stale_success_survives_failure_but_has_age_limit(monkeypatch):
    key = ("internetCoverage", *coordinate())
    body = png()
    internet._remember(key, body, time.time() - 2 * internet.TTL)
    monkeypatch.setattr(
        internet, "_fetch", lambda *args: (_ for _ in ()).throw(OSError("temporary outage"))
    )
    assert internet.get_tile(*key)[::2] == (body, True)
    internet._remember(key, body, time.time() - internet.MAX_STALE - 1)
    with pytest.raises(HTTPException):
        internet.get_tile(*key)


def test_parallel_same_tile_fetches_once(monkeypatch):
    calls = []

    def fetch(*args):
        calls.append(args)
        time.sleep(0.02)
        return png()

    monkeypatch.setattr(internet, "_fetch", fetch)
    with ThreadPoolExecutor(6) as pool:
        results = list(
            pool.map(lambda _: internet.get_tile("internetCoverage", *coordinate()), range(6))
        )
    assert len(calls) == 1 and all(row[0] == results[0][0] for row in results)


def test_routes_validate_and_provide_attributed_manifest(monkeypatch):
    app = FastAPI()
    app.include_router(internet.router)
    client = TestClient(app)
    monkeypatch.setattr(internet, "_fetch", lambda *args: pytest.fail("Unexpected source request"))
    assert client.get("/api/v1/map/internet/private/12/2322/1256.png").status_code == 404
    assert client.get("/api/v1/map/internet/internetCoverage/21/1/1.png").status_code == 400
    assert client.get("/api/v1/map/internet/internetCoverage/5/1/1.png").status_code == 200
    manifest = client.get("/api/v1/map/internet/manifest").json()
    assert manifest["available"] is True
    assert manifest["source"]["accessConstraints"] == "NONE"
    assert manifest["source"]["licence"] is None and manifest["reportingPeriod"] is None
    assert all("Platjoslas karte" in item["attribution"] for item in manifest["layers"].values())


def test_disk_pruning_respects_configured_count(monkeypatch):
    monkeypatch.setattr(internet, "MAX_FILES", 2)
    monkeypatch.setattr(internet, "_LAST_PRUNE", float("-inf"))
    for y in range(4):
        path = internet._path(("internetCoverage", 12, 2322, y))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png())
    internet._prune()
    assert len(list(internet.ROOT.rglob("*.png"))) == 2


def test_legend_uses_official_public_group_and_scale(monkeypatch):
    query = parse_qs(urlsplit(internet.legend_url("internetMobile", 12)).query)
    assert query["REQUEST"] == ["GetLegendGraphic"]
    assert query["LAYER"] == ["ppgis:mobile_connections_public"]
    assert float(query["SCALE"][0]) == pytest.approx(34123.67334159654)
    calls = []
    monkeypatch.setattr(
        internet, "_fetch_legend", lambda *args: calls.append(args) or png((158, 352))
    )
    assert internet.legend("internetMobile", 12).body == internet.legend("internetMobile", 12).body
    assert len(calls) == 1
    with pytest.raises(HTTPException):
        internet.legend("private", 12)


def test_grid_style_retains_official_classes_without_zoom_gate():
    q = parse_qs(
        urlsplit(internet.grid_url("internetCoverage", internet.tile_bounds(*coordinate()))).query
    )
    assert q["LAYERS"] == ["ppgis:best_connections_grid_public"]
    assert "MaxScaleDenominator" not in q["SLD_BODY"][0]
    assert "max_download_speed" in q["SLD_BODY"][0]
    assert "#2D9C00" in q["SLD_BODY"][0]
    assert "ruleEvaluation" in q["SLD_BODY"][0]


def test_large_grid_tile_subdivides_and_caches_real_pixels(monkeypatch):
    z, x, y = coordinate()
    bounds = internet.tile_bounds(z, x, y)
    calls = []

    def request(url):
        q = parse_qs(urlsplit(url).query)
        box = tuple(map(float, q["BBOX"][0].split(",")))
        calls.append(box)
        if box == bounds:
            raise OSError("source render limit")
        return png()

    monkeypatch.setattr(internet, "_request_image", request)
    data = internet.grid_tile("internetCoverage", z, x, y)
    assert len(calls) == 5
    with Image.open(BytesIO(data)) as image:
        assert image.getpixel((128, 128)) == (12, 123, 34, 180)
    assert internet.grid_tile("internetCoverage", z, x, y) == data
    assert len(calls) == 5


def test_failed_child_does_not_publish_partial_overview(monkeypatch):
    monkeypatch.setattr(
        internet, "_request_image", lambda url: (_ for _ in ()).throw(OSError("unavailable"))
    )
    z, x, y = coordinate()
    with pytest.raises(OSError):
        internet.grid_tile("internetCoverage", z, x, y)
    assert not internet._path(("internetCoverage", z, x, y)).exists()


def test_pending_grid_never_returns_cached_administrative_maxima(monkeypatch):
    monkeypatch.setattr(internet, "overview_ready", lambda kind: False)
    internet._save(("internetCoverage-native", *coordinate()), png(), time.time())
    monkeypatch.setattr(internet, "_fetch", lambda *args: pytest.fail("No administrative fallback"))
    with pytest.raises(HTTPException) as caught:
        internet.get_tile("internetCoverage", *coordinate())
    assert caught.value.status_code == 503


def test_speed_palette_preserves_classes_and_missing_data():
    image = Image.new("RGBA", (256, 256))
    for x, (old, new, _) in enumerate(internet.SPEED_BANDS):
        image.putpixel((x, 0), (*bytes.fromhex(old[1:]), 179))
    image.putpixel((10, 0), (1, 2, 3, 179))
    out = BytesIO()
    image.save(out, "PNG")
    coloured = Image.open(BytesIO(internet.colour_speed_grid(out.getvalue())))
    for x, (_, new, _) in enumerate(internet.SPEED_BANDS):
        assert coloured.getpixel((x, 0)) == (*bytes.fromhex(new[1:]), 230)
    assert coloured.getpixel((10, 0))[3] == 0
    assert coloured.getpixel((20, 20))[3] == 0


def test_detailed_zoom_uses_grid_not_administrative_group(monkeypatch):
    monkeypatch.setattr(internet, "overview_ready", lambda kind: True)
    calls = []
    monkeypatch.setattr(internet, "grid_tile", lambda *args: calls.append(args) or png())
    internet._fetch("internetCoverage", internet.tile_bounds(16, 37156, 20060))
    assert calls == [("internetCoverage", 16, 37156, 20060)]


def test_pruning_preserves_country_overviews(monkeypatch):
    monkeypatch.setattr(internet, "MAX_FILES", 1)
    monkeypatch.setattr(internet, "_LAST_PRUNE", float("-inf"))
    overview = internet._path(("internetCoverage", 5, 17, 10))
    detail = internet._path(("internetCoverage", 12, 2322, 1256))
    for path in [overview, detail]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png())
    internet._prune()
    assert overview.exists() and not detail.exists()


def test_inspection_excludes_neighbouring_cells_and_invalid_speeds(monkeypatch):
    import json

    lng, lat = 24.1, 56.9
    x = lng * internet.HALF / 180
    y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137

    def feature(dx, speed):
        return {
            "id": str(dx),
            "geometry": {
                "type": "Polygon",
                "coordinates": [
                    [
                        [x + dx - 2, y - 2],
                        [x + dx + 2, y - 2],
                        [x + dx + 2, y + 2],
                        [x + dx - 2, y + 2],
                        [x + dx - 2, y - 2],
                    ]
                ],
            },
            "properties": {"max_download_speed": speed},
        }

    response = BytesIO(
        json.dumps({"features": [feature(0, 300), feature(10, 1000), feature(0, -1)]}).encode()
    )
    monkeypatch.setattr(internet._HTTP, "open", lambda *args, **kwargs: response)
    internet._inspect_speed.cache_clear()
    result = internet.inspect_speed("internetCoverage", lng, lat)
    assert [item["title"] for item in result["items"]] == ["300 Mb/s"]
    for bad in [(float("nan"), lat), (lng, float("inf")), (0, 0)]:
        with pytest.raises(HTTPException):
            internet.inspect_speed("internetCoverage", *bad)


def test_slow_focus_keeps_slow_cells_and_only_dims_faster_cells():
    image = Image.new("RGBA", (256, 256))
    for x, (old, _, _) in enumerate(internet.SPEED_BANDS):
        image.putpixel((x, 0), (*bytes.fromhex(old[1:]), 179))
    out = BytesIO()
    image.save(out, "PNG")
    coloured = Image.open(BytesIO(internet.colour_speed_grid(out.getvalue(), True)))
    assert [coloured.getpixel((x, 0))[3] for x in range(7)] == [230, 230, 230, 230, 35, 35, 35]
    assert coloured.getpixel((20, 20))[3] == 0


def test_missing_detail_uses_correct_parent_quadrant_without_waiting(monkeypatch):
    kind, z, x, y = "internetCoverage", 9, 286, 157
    image = Image.new("RGBA", (256, 256), (192, 192, 192, 179))
    image.paste((128, 211, 38, 179), (0, 128, 128, 256))
    out = BytesIO()
    image.save(out, "PNG")
    internet._save((kind, z - 1, x // 2, y // 2), out.getvalue(), time.time())
    jobs = []
    monkeypatch.setattr(internet, "_schedule_detail", lambda key: jobs.append(key), raising=False)
    monkeypatch.setattr(
        internet, "_fetch", lambda *args: pytest.fail("Foreground must not wait for WMS")
    )
    data, fetched, provisional = internet.get_tile(kind, z, x, y)
    with Image.open(BytesIO(data)) as tile:
        assert tile.getpixel((0, 0)) == tile.getpixel((255, 255)) == (128, 211, 38, 179)
    assert provisional and fetched is not None
    assert jobs == [(kind, z, x, y)]
    assert not internet._path((kind, z, x, y)).exists()  # Never cache a preview as real detail.


def test_parent_preview_handles_subpixel_crop_at_maximum_zoom(monkeypatch):
    kind, z, x, y = "internetCoverage", 18, 148620, 80245
    internet._save((kind, 8, x // 1024, y // 1024), png(), time.time())
    monkeypatch.setattr(internet, "_schedule_detail", lambda key: None, raising=False)
    monkeypatch.setattr(internet, "_fetch", lambda *args: pytest.fail("No blocking source request"))
    data, _, provisional = internet.get_tile(kind, z, x, y)
    with Image.open(BytesIO(data)) as image:
        assert image.getpixel((128, 128)) == (12, 123, 34, 180)
    assert provisional


def test_background_refresh_is_bounded_deduplicated_and_retries_after_cooldown(monkeypatch):
    jobs = []

    class Pool:
        def submit(self, fn, key):
            jobs.append((fn, key))

    monkeypatch.setattr(internet, "_DETAIL_POOL", Pool())
    monkeypatch.setattr(internet, "_DETAIL_PENDING", set())
    monkeypatch.setattr(internet, "_DETAIL_RETRY", internet.OrderedDict())
    keys = [("internetCoverage", 9, 286 + i, 157) for i in range(6)]
    for key in keys + keys:
        SCHEDULE_DETAIL(key)
    assert len(jobs) == len(internet._DETAIL_PENDING) == 4
    monkeypatch.setattr(
        internet, "_fetch", lambda *args: (_ for _ in ()).throw(OSError("source timeout"))
    )
    fn, key = jobs[0]
    fn(key)
    assert key not in internet._DETAIL_PENDING
    SCHEDULE_DETAIL(key)
    assert len(jobs) == 4  # Failure cooldown, no retry storm.
    internet._DETAIL_RETRY[key] = 0
    SCHEDULE_DETAIL(key)
    assert len(jobs) == 5


def test_parent_stays_available_during_rebuild_and_is_replaced_by_real_detail(monkeypatch):
    import threading

    key = ("internetCoverage", 9, 286, 157)
    internet._save((key[0], 8, key[2] // 2, key[3] // 2), png(), time.time())
    started, finish = threading.Event(), threading.Event()

    def fetch(*args):
        started.set()
        assert finish.wait(2)
        return internet._EMPTY

    monkeypatch.setattr(internet, "_fetch", fetch)
    with ThreadPoolExecutor(1) as pool:
        task = pool.submit(internet._refresh_detail, key)
        assert started.wait(1)
        try:
            data, _, provisional = internet.get_tile(*key)
            assert provisional and data != internet._EMPTY
        finally:
            finish.set()
        task.result(timeout=2)
    assert internet.get_tile(*key)[::2] == (internet._EMPTY, False)
