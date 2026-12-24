import math
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from urllib.parse import parse_qs, urlparse
from urllib.request import HTTPRedirectHandler

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from atlas.maps.context import planning


@pytest.fixture(autouse=True)
def clear_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(planning, "PREPARED_DIR", tmp_path)
    planning._CACHE.clear()
    planning._FLIGHTS.clear()
    planning._DETAIL_CACHE.clear()
    planning._DETAIL_FLIGHTS.clear()
    planning._DETAIL_RETRY.clear()


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(planning.router)
    return TestClient(app)


def png(size=(256, 256)):
    out = BytesIO()
    Image.new("RGBA", size, (10, 20, 30, 255)).save(out, "PNG")
    return out.getvalue()


def riga(z):
    return (
        z,
        int((24.12 + 180) / 360 * 2**z),
        int((1 - math.asinh(math.tan(math.radians(56.95))) / math.pi) / 2 * 2**z),
    )


@pytest.mark.parametrize(
    "kind", ["restrictions", "specialConditions", "riskZones", "localPlans", "detailedPlans"]
)
def test_overview_has_fixed_style_no_scale_suppression_and_correct_filter(kind, monkeypatch):
    urls = []
    monkeypatch.setattr(planning, "_download", lambda url: urls.append(url) or png())
    planning._tile(kind, *riga(6))
    parsed = urlparse(urls[0])
    query = parse_qs(parsed.query)
    assert parsed.netloc == "geo-dpps.viss.gov.lv"
    layer, cql, color = planning.PLANNING_LAYERS[kind]
    assert query["LAYERS"] == [layer]
    assert "<Name>" + layer + "</Name>" in query["SLD_BODY"][0]
    assert color in query["SLD_BODY"][0]
    assert "ScaleDenominator" not in query["SLD_BODY"][0]
    assert "Geometry" not in query["SLD_BODY"][0]  # No invented geometry transforms.
    assert query["WIDTH"] == query["HEIGHT"] == ["256"]
    assert query.get("CQL_FILTER") == ([cql] if cql else None)
    assert query["SRS"] == ["EPSG:900913"]


def test_close_view_preserves_original_provider_style_and_zoning_all_scales(monkeypatch):
    urls = []
    monkeypatch.setattr(planning, "_download", lambda url: urls.append(url) or png())
    planning._tile("localPlans", *riga(13))
    planning._tile("zoning", *riga(6))
    for url in urls:
        assert "SLD_BODY" not in parse_qs(urlparse(url).query)
    assert parse_qs(urlparse(urls[0]).query)["CQL_FILTER"] == ["kods='40603'"]


def test_tile_cache_and_bounds(client, monkeypatch):
    calls = []
    monkeypatch.setattr(planning, "_download", lambda url: calls.append(url) or png())
    path = "/api/v1/map/planning/restrictions/" + "/".join(map(str, riga(6))) + ".png"
    first, second = client.get(path), client.get(path)
    assert first.status_code == second.status_code == 200 and first.content == second.content
    assert len(calls) == 1 and first.headers["cache-control"] == "public, max-age=900"
    for part in [
        "unknown/6/1/1",
        "restrictions/3/1/1",
        "restrictions/21/1/1",
        "restrictions/6/-1/1",
        "restrictions/6/64/1",
    ]:
        assert client.get("/api/v1/map/planning/" + part + ".png").status_code in (400, 404)
    assert len(calls) == 1


def test_outside_latvia_locally_transparent(monkeypatch):
    monkeypatch.setattr(planning, "_download", lambda url: pytest.fail("unexpected remote query"))
    image = Image.open(BytesIO(planning._tile("riskZones", 6, 0, 0)))
    assert image.size == (256, 256) and image.getchannel("A").getbbox() is None


@pytest.mark.parametrize(
    "data", [b"<ServiceException>Error</ServiceException>", png((512, 512)), png()[:-20]]
)
def test_bad_source_images_not_cached(client, monkeypatch, data):
    monkeypatch.setattr(planning, "_download", lambda url: data)
    path = "/api/v1/map/planning/restrictions/" + "/".join(map(str, riga(6))) + ".png"
    assert client.get(path).status_code == 502
    assert not planning._CACHE and not planning._FLIGHTS


def test_singleflight_and_retry():
    calls = []

    def load():
        calls.append(1)
        time.sleep(0.04)
        return b"result"

    with ThreadPoolExecutor(max_workers=4) as executor:
        values = list(executor.map(lambda _: planning._cached(("layer", 6, 1, 1), load), range(4)))
    assert values == [b"result"] * 4 and len(calls) == 1

    def failure():
        raise ValueError("upstream")

    with pytest.raises(ValueError):
        planning._cached(("fail",), failure)
    assert planning._cached(("fail",), lambda: b"ok") == b"ok"
    assert not planning._FLIGHTS


def test_response_size_and_redirect_bounds(monkeypatch):
    handler = next(h for h in planning._HTTP.handlers if isinstance(h, HTTPRedirectHandler))
    with pytest.raises(ValueError):
        handler.redirect_request(None, None, 302, "", {}, "https://unexpected.example")

    class Source:
        def open(self, *a, **kw):
            return BytesIO(b"a" * (planning._MAX_BYTES + 1))

    monkeypatch.setattr(planning, "_HTTP", Source())
    with pytest.raises(ValueError):
        planning._download(planning.PLANNING_ENDPOINT)


def test_prepared_country_tiles_preserve_native_resolution_and_survive_restart(client, monkeypatch):
    calls = []

    def download(url, **kwargs):
        calls.append((url, kwargs))
        query = parse_qs(urlparse(url).query)
        size = (int(query["WIDTH"][0]), int(query["HEIGHT"][0]))
        image = Image.new("RGBA", size)
        for x in range(size[0]):
            for y in range(size[1]):
                image.putpixel((x, y), (x % 256, y % 256, x // 256, 255))
        out = BytesIO()
        image.save(out, "PNG")
        return out.getvalue()

    monkeypatch.setattr(planning, "_download", download)
    prepared = planning.prepare_overview("restrictions", 4)
    assert prepared["tiles"] == 4 and len(calls) == 1
    query = parse_qs(urlparse(calls[0][0]).query)
    assert query["WIDTH"] == query["HEIGHT"] == ["512"]
    assert query["SRS"] == ["EPSG:900913"] and "SLD_BODY" in query
    assert calls[0][1] == {"prepared": True}
    planning._CACHE.clear()
    monkeypatch.setattr(
        planning, "_download", lambda _: pytest.fail("no remote dependency after restart")
    )
    x0, y0, x1, y1 = planning._grid(4)
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            response = client.get(f"/api/v1/map/planning/restrictions/4/{x}/{y}.png")
            assert response.status_code == 200
            assert Image.open(BytesIO(response.content)).getpixel((80, 90)) == (80, 90, x - x0, 255)


def test_prepared_stale_generation_served_while_refreshing(client, monkeypatch):
    import json

    monkeypatch.setattr(planning, "_download", lambda *a, **kw: png((512, 512)))
    planning.prepare_overview("localPlans", 4)
    root = planning.PREPARED_DIR / "localPlans" / "4"
    path = root / "current.json"
    manifest = json.loads(path.read_text())
    manifest["fetched_at"] -= planning._PREPARED_TTL + 1
    path.write_text(json.dumps(manifest))
    refreshes = []
    monkeypatch.setattr(planning, "_refresh", lambda *args: refreshes.append(args))
    monkeypatch.setattr(
        planning, "_download", lambda *a, **kw: pytest.fail("stale complete tiles must not block")
    )
    x, y, _, _ = planning._grid(4)
    response = client.get(f"/api/v1/map/planning/localPlans/4/{x}/{y}.png")
    assert response.status_code == 200
    assert refreshes == [("localPlans", 4)]
    assert response.headers["x-map-snapshot-state"] == "stale-refreshing"
    assert "+00:00" in response.headers["x-map-snapshot-generated"]


def test_failed_preparation_keeps_last_complete_generation(monkeypatch):
    monkeypatch.setattr(planning, "_download", lambda *a, **kw: png((512, 512)))
    planning.prepare_overview("riskZones", 4)
    path = planning.PREPARED_DIR / "riskZones" / "4" / "current.json"
    before = path.read_bytes()
    monkeypatch.setattr(planning, "_download", lambda *a, **kw: b"upstream failed")
    with pytest.raises(OSError):
        planning.prepare_overview("riskZones", 4)
    assert path.read_bytes() == before
    x, y, _, _ = planning._grid(4)
    assert planning._prepared_tile("riskZones", 4, x, y)


def test_prepared_tiles_do_not_wait_for_live_provider_slots(client, monkeypatch):
    monkeypatch.setattr(planning, "_download", lambda *a, **kw: png((512, 512)))
    planning.prepare_overview("zoning", 4)
    for _ in range(6):
        assert planning._WORKERS.acquire(blocking=False)
    try:
        x, y, _, _ = planning._grid(4)
        assert client.get(f"/api/v1/map/planning/zoning/4/{x}/{y}.png").status_code == 200
    finally:
        for _ in range(6):
            planning._WORKERS.release()


def test_readiness_requires_every_tile_without_network_or_refresh(monkeypatch):
    monkeypatch.setattr(planning, "_download", lambda *a, **kw: png((512, 512)))
    planning.prepare_overview("restrictions", 4)
    monkeypatch.setattr(
        planning, "_download", lambda *a, **kw: pytest.fail("readiness must be offline")
    )
    monkeypatch.setattr(planning, "_refresh", lambda *a: pytest.fail("readiness must be read only"))
    status = planning.prepared_status()
    assert status["ready"] is False
    ready = [item for item in status["sources"] if item["ready"]]
    assert len(ready) == 1 and ready[0]["kind"] == "restrictions" and ready[0]["tiles"] == 4
    import json

    root = planning.PREPARED_DIR / "restrictions" / "4"
    manifest = json.loads((root / "current.json").read_text())
    x, y, _, _ = planning._grid(4)
    (root / manifest["generation"] / f"{x}-{y}.png").unlink()
    assert not any(item["ready"] for item in planning.prepared_status()["sources"])


def test_generation_path_traversal_rejected(monkeypatch):
    import json

    root = planning.PREPARED_DIR / "restrictions" / "4"
    root.mkdir(parents=True)
    (root / "current.json").write_text(
        json.dumps(
            {
                "version": 1,
                "generation": "../../outside",
                "grid": list(planning._grid(4)),
                "fetched_at": time.time(),
            }
        )
    )
    assert planning._prepared_tile("restrictions", 4, 8, 4) is None
    assert not planning.prepared_status()["ready"]


def test_detail_singleflight_native_pixels_and_disk_restart(client, monkeypatch):
    import threading

    calls = []
    image = Image.new("RGBA", (256, 256))
    for x in range(256):
        for y in range(256):
            image.putpixel((x, y), (x, y, (x + y) % 256, 255))
    out = BytesIO()
    image.save(out, "PNG")
    native = out.getvalue()
    barrier = threading.Barrier(4)

    def download(url):
        calls.append(url)
        time.sleep(0.05)
        return native

    monkeypatch.setattr(planning, "_download", download)
    z, x, y = riga(16)

    def get(_):
        barrier.wait()
        return planning.planning_tile("restrictions", z, x, y).body

    with ThreadPoolExecutor(max_workers=4) as executor:
        tiles = list(executor.map(get, range(4)))
    assert len(calls) == 1 and tiles == [native] * 4
    query = parse_qs(urlparse(calls[0]).query)
    assert query["WIDTH"] == query["HEIGHT"] == ["256"] and "SLD_BODY" not in query
    assert list(map(float, query["BBOX"][0].split(","))) == list(planning._bounds(z, x, y))
    planning._DETAIL_CACHE.clear()
    monkeypatch.setattr(
        planning, "_download", lambda _: pytest.fail("disk restart must not refetch")
    )
    assert planning.planning_tile("restrictions", z, x, y).body == native


def test_stale_detail_returns_before_slow_failed_refresh(monkeypatch):
    import os
    import threading

    z, x, y = riga(16)
    key = ("restrictions", z, x, y)
    path = planning.detail_path(key)
    path.parent.mkdir(parents=True)
    old = png()
    path.write_bytes(old)
    past = time.time() - planning._DETAIL_TTL - 100
    os.utime(path, (past, past))
    started = threading.Event()
    release = threading.Event()
    done = threading.Event()

    def slow(url):
        started.set()
        release.wait(3)
        done.set()
        raise ValueError("provider unavailable")

    monkeypatch.setattr(planning, "_download", slow)
    t = time.perf_counter()
    response = planning.planning_tile("restrictions", z, x, y)
    assert time.perf_counter() - t < 0.5 and response.status_code == 200
    assert response.headers["x-map-snapshot-state"] == "stale-refreshing"
    assert started.wait(1)
    future = planning._DETAIL_FLIGHTS[key]
    release.set()
    with pytest.raises(ValueError):
        future.result(timeout=2)
    assert path.read_bytes() == old
    assert planning.planning_tile("restrictions", z, x, y).status_code == 200


def test_detail_wrong_resolution_never_persisted(client, monkeypatch):
    monkeypatch.setattr(planning, "_download", lambda _: png((512, 512)))
    z, x, y = riga(16)
    response = client.get(f"/api/v1/map/planning/restrictions/{z}/{x}/{y}.png")
    assert response.status_code == 502
    assert not planning._DETAIL_CACHE
    assert not list(planning.PREPARED_DIR.rglob("*.png"))


def test_detail_cache_does_not_replace_country_snapshots(monkeypatch):
    monkeypatch.setattr(planning, "_download", lambda *a, **kw: png((512, 512)))
    planning.prepare_overview("restrictions", 4)
    manifest = (planning.PREPARED_DIR / "restrictions" / "4" / "current.json").read_bytes()
    monkeypatch.setattr(planning, "_download", lambda _: png())
    planning.planning_tile("restrictions", *riga(16))
    assert (planning.PREPARED_DIR / "restrictions" / "4" / "current.json").read_bytes() == manifest


def test_detail_outside_latvia_never_fetches(monkeypatch):
    monkeypatch.setattr(planning, "_download", lambda _: pytest.fail("no source coverage"))
    response = planning.planning_tile("restrictions", 16, 0, 0)
    assert Image.open(BytesIO(response.body)).getchannel("A").getbbox() is None


def test_detail_async_wait_does_not_occupy_executor_and_cancel_sibling(monkeypatch):
    import asyncio
    import threading

    started = threading.Event()
    release = threading.Event()
    calls = []

    def slow(url):
        calls.append(url)
        started.set()
        release.wait(3)
        return png()

    monkeypatch.setattr(planning, "_download", slow)
    z, x, y = riga(16)
    x -= x % 2
    y -= y % 2

    async def scenario():
        # Only one worker for short disk work. Waiting upstream must not
        # occupy it, even with many subscribers to the same pending tile.
        loop = asyncio.get_running_loop()
        loop.set_default_executor(ThreadPoolExecutor(max_workers=1))
        requests = [
            asyncio.create_task(planning.get_planning_tile("restrictions", z, x, y))
            for dx, dy in [(0, 0), (1, 0), (0, 1), (1, 1)]
        ]
        for _ in range(100):
            if started.is_set():
                break
            await asyncio.sleep(0.005)
        assert started.is_set()
        assert await asyncio.wait_for(asyncio.to_thread(lambda: "free"), 0.3) == "free"
        requests[0].cancel()
        with pytest.raises(asyncio.CancelledError):
            await requests[0]
        release.set()
        responses = await asyncio.gather(*requests[1:])
        assert all(response.status_code == 200 for response in responses)

    try:
        asyncio.run(scenario())
    finally:
        release.set()
    assert len(calls) == 1


def test_regional_detail_keeps_single_native_tile_to_avoid_overfetch(monkeypatch):
    urls = []
    monkeypatch.setattr(planning, "_download", lambda url: urls.append(url) or png())
    z, x, y = riga(10)
    assert planning.planning_tile("restrictions", z, x, y).status_code == 200
    query = parse_qs(urlparse(urls[0]).query)
    assert query["WIDTH"] == query["HEIGHT"] == ["256"]
    assert list(map(float, query["BBOX"][0].split(","))) == list(planning._bounds(z, x, y))
    planning._DETAIL_CACHE.clear()
    monkeypatch.setattr(
        planning, "_download", lambda _: pytest.fail("regional detail persists too")
    )
    assert planning.planning_tile("restrictions", z, x, y).status_code == 200
