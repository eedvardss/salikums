import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from atlas.maps.context import tiles


def png(color=(20, 80, 100, 255), size=(256, 256)):
    out = BytesIO()
    Image.new("RGBA", size, color).save(out, "PNG")
    return out.getvalue()


@pytest.fixture(autouse=True)
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(tiles, "ROOT", tmp_path)
    tiles._CACHE.clear()
    tiles._RETRY.clear()
    tiles._FLIGHTS.clear()


@pytest.mark.parametrize(
    "kind,layer,crs",
    [
        ("floodSea", "1", "EPSG:3857"),
        ("noiseRigaNight", "8", "EPSG:3857"),
        ("forestStands", "vmd_lc_values", "EPSG:900913"),
    ],
)
def test_sources_and_original_classification(kind, layer, crs):
    url = tiles._url(kind, (1, 2, 3, 4))
    assert urlsplit(url).hostname == "geo-dpps.viss.gov.lv"
    query = parse_qs(urlsplit(url).query, keep_blank_values=True)
    assert query["LAYERS"] == [layer] and query["SRS"] == [crs]
    assert query["WIDTH"] == ["256"] and query["HEIGHT"] == ["256"]
    assert query["STYLES"] == [""]
    assert query["TRANSPARENT"] == ["true"]


@pytest.mark.parametrize(
    "kind,z,x,y",
    [("other", 4, 9, 4), ("floodSea", 3, 9, 4), ("floodSea", 20, 9, 4), ("forestStands", 4, -1, 4)],
)
def test_invalid_request_does_not_fetch(kind, z, x, y, monkeypatch):
    monkeypatch.setattr(tiles, "_fetch", lambda *a: pytest.fail("invalid request reached network"))
    app = FastAPI()
    app.include_router(tiles.router)
    assert TestClient(app).get(f"/api/v1/map/context/{kind}/{z}/{x}/{y}.png").status_code in (
        400,
        404,
    )


def test_outside_country_no_network_no_disk(monkeypatch):
    monkeypatch.setattr(tiles, "_fetch", lambda *a: pytest.fail("outside request reached network"))
    data, _ = tiles.tile("floodSea", 4, 0, 0)
    assert data == tiles._EMPTY and not list(tiles.ROOT.rglob("*.png"))


def test_disk_cache_survives_memory_eviction(monkeypatch):
    calls = []
    monkeypatch.setattr(tiles, "_fetch", lambda *a: calls.append(a) or png())
    first, _ = tiles.tile("floodSea", 4, 9, 4)
    tiles._CACHE.clear()
    second, _ = tiles.tile("floodSea", 4, 9, 4)
    assert first == second and len(calls) == 1


def test_stale_data_returns_immediately_while_refresh_in_progress(monkeypatch):
    key = ("floodSea", 4, 9, 4)
    tiles._save(key, png(), time.time() - tiles.TTL - 1)
    path = tiles.tile_path(key)
    old = time.time() - tiles.TTL - 1
    os.utime(path, (old, old))
    entered = threading.Event()
    finish = threading.Event()

    def fetch(*args):
        entered.set()
        assert finish.wait(3)
        return png((200, 0, 0, 255))

    monkeypatch.setattr(tiles, "_fetch", fetch)
    try:
        start = time.monotonic()
        data, _ = tiles.tile(*key)
        assert time.monotonic() - start < 0.2 and data == png()
        assert entered.wait(1)
    finally:
        finish.set()
        with tiles._LOCK:
            future = tiles._FLIGHTS.get(key)
        if future:
            future.result(timeout=2)


def test_invalid_provider_images_not_cached(monkeypatch):
    monkeypatch.setattr(tiles, "_fetch", lambda *a: tiles._validate_png(b"<ServiceException/>"))
    with pytest.raises(HTTPException):
        tiles.tile("floodSea", 4, 9, 4)
    assert not list(tiles.ROOT.rglob("*.png"))
    with pytest.raises(ValueError):
        tiles._validate_png(png(size=(512, 256)))


def test_native_grid_atlas_is_one_request_and_lossless(monkeypatch):
    calls = []
    atlas_data = []

    def fetch(kind, bounds, width, height):
        calls.append((kind, bounds, width, height))
        # Tile-dependent colour exposes incorrect crop origin/resampling.
        image = Image.new("RGBA", (width, height))
        for y in range(height):
            for x in range(width):
                image.putpixel((x, y), ((x // 256) * 50, (y // 256) * 70, x % 256, 255))
        out = BytesIO()
        image.save(out, "PNG")
        atlas_data.append(image)
        return out.getvalue()

    monkeypatch.setattr(tiles, "_atlas_request", fetch)
    result = tiles.prepare_atlas("floodSea", 4)
    assert len(calls) == 1
    keys = list(tiles.national_tiles(4, 4))
    minx = min(k[1] for k in keys)
    miny = min(k[2] for k in keys)
    maxx = max(k[1] for k in keys)
    maxy = max(k[2] for k in keys)
    a = tiles.tile_bounds(4, minx, miny)
    b = tiles.tile_bounds(4, maxx, maxy)
    assert calls[0][1] == (a[0], b[1], b[2], a[3])
    assert calls[0][2:] == ((maxx - minx + 1) * 256, (maxy - miny + 1) * 256)
    for z, x, y in keys:
        with Image.open(tiles.tile_path(("floodSea", z, x, y))) as image:
            expected = atlas_data[0].crop(
                ((x - minx) * 256, (y - miny) * 256, (x - minx + 1) * 256, (y - miny + 1) * 256)
            )
            assert image.tobytes() == expected.tobytes()
    assert result["paintedPixels"] == calls[0][2] * calls[0][3]


def test_atlas_transient_retry_and_permanent_failure_no_publication(monkeypatch):
    calls = []

    def fetch(kind, bounds, width, height):
        calls.append(1)
        if len(calls) == 1:
            raise TimeoutError("transient")
        return png(size=(width, height))

    monkeypatch.setattr(tiles, "_atlas_request", fetch)
    monkeypatch.setattr(tiles.time, "sleep", lambda *a: None)
    tiles.prepare_atlas("noiseRail", 4)
    assert len(calls) == 2
    monkeypatch.setattr(tiles, "_atlas_request", lambda *a: (_ for _ in ()).throw(TimeoutError()))
    with pytest.raises(TimeoutError):
        tiles.prepare_atlas("noiseAirport", 4, attempts=2)
    assert not list(tiles.layer_dir("noiseAirport").rglob("*.png"))


def test_readiness_offline_and_blank_is_not_invented_visibility(monkeypatch):
    monkeypatch.setattr(tiles, "_atlas_request", lambda k, b, w, h: png((0, 0, 0, 0), (w, h)))
    tiles.prepare_atlas("forestStands", 4)
    monkeypatch.setattr(tiles, "_fetch", lambda *a: pytest.fail("status must be offline"))
    report = tiles.readiness(["forestStands"], 4)
    assert report["complete"] and report["missing"] == 0
    assert report["coverage"]["forestStands:z4"]["paintedPixels"] == 0
    tiles.tile_path(("forestStands", 4, 9, 4)).unlink()
    report = tiles.readiness(["forestStands"], 4)
    assert not report["complete"] and report["missing"] == 1


def test_memory_and_disk_resource_bounds(monkeypatch):
    monkeypatch.setattr(tiles._CACHE, "max_bytes", 10)
    tiles._remember(("floodSea", 4, 9, 4), png(), time.time())
    assert not tiles._CACHE
    monkeypatch.setattr(tiles, "MAX_FILES", 1)
    tiles._save(("floodSea", 4, 9, 4), png(), time.time())
    tiles._save(("floodSea", 12, 2324, 1253), png(), time.time())
    tiles._prune()
    assert tiles.tile_path(("floodSea", 4, 9, 4)).exists()
    assert not tiles.tile_path(("floodSea", 12, 2324, 1253)).exists()


def test_forest_atlas_blocks_keep_native_resolution_and_cover_every_tile(monkeypatch):
    calls = []

    def fetch(kind, bounds, width, height):
        calls.append((bounds, width, height))
        return png(size=(width, height))

    monkeypatch.setattr(tiles, "_atlas_request", fetch)
    result = tiles.prepare_atlas("forestStands", 8)
    assert result["requests"] == 4 and result["tiles"] == 35
    assert all(w <= 1024 and h <= 1024 for _, w, h in calls)
    native_pixel = tiles.HALF * 2 / 2**8 / 256
    assert all(abs((bounds[2] - bounds[0]) / w - native_pixel) < 1e-8 for bounds, w, h in calls)
    for key in tiles.national_tiles(8, 8):
        assert tiles.tile_path(("forestStands", *key)).is_file()


def test_closeup_neighbors_share_one_native_metatile(monkeypatch):
    entered = threading.Event()
    finish = threading.Event()
    calls = []
    image = Image.new("RGBA", (512, 512))
    colors = [(10, 20, 30, 255), (40, 50, 60, 255), (70, 80, 90, 255), (100, 110, 120, 255)]
    for i, color in enumerate(colors):
        image.paste(color, ((i % 2) * 256, (i // 2) * 256, (i % 2 + 1) * 256, (i // 2 + 1) * 256))
    out = BytesIO()
    image.save(out, "PNG")

    def fetch(kind, bounds):
        calls.append(bounds)
        entered.set()
        assert finish.wait(3)
        return out.getvalue()

    monkeypatch.setattr(tiles, "_fetch_metatile", fetch)
    keys = [("floodSea", 16, 37192 + dx, 20116 + dy) for dy in range(2) for dx in range(2)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(tiles.tile, *key) for key in keys]
        try:
            assert entered.wait(1)
        finally:
            finish.set()
        results = [future.result(timeout=3) for future in futures]
    assert len(calls) == 1
    a = tiles.tile_bounds(16, 37192, 20116)
    b = tiles.tile_bounds(16, 37193, 20117)
    assert calls[0] == (a[0], b[1], b[2], a[3])
    assert (calls[0][2] - calls[0][0]) / 512 == pytest.approx((a[2] - a[0]) / 256)
    for key, result, color in zip(keys, results, colors, strict=False):
        with Image.open(BytesIO(result[0])) as cropped:
            assert cropped.getpixel((120, 120)) == color
        assert tiles.tile_path(key).is_file()
    tiles._CACHE.clear()
    monkeypatch.setattr(
        tiles, "_fetch_metatile", lambda *a: pytest.fail("adjacent tile not persisted")
    )
    assert all(tiles.tile(*key)[0] == result[0] for key, result in zip(keys, results, strict=False))


def test_metatile_failure_preserves_stale_children_and_never_caches_blank(monkeypatch):
    keys = [("floodSea", 16, 37192 + dx, 20116 + dy) for dy in range(2) for dx in range(2)]
    old = png((240, 10, 20, 255))
    for key in keys:
        tiles._save(key, old, time.time() - tiles.TTL - 5)
    monkeypatch.setattr(tiles, "_fetch_metatile", lambda *a: (_ for _ in ()).throw(TimeoutError()))
    future = tiles._schedule(keys[-1])
    with pytest.raises(TimeoutError):
        future.result(timeout=2)
    assert all(tiles.tile_path(key).read_bytes() == old for key in keys)
    assert tiles.tile(*keys[1])[0] == old
    with pytest.raises(HTTPException):
        tiles.tile("floodSea", 16, 37194, 20116)
    assert not tiles.tile_path(("floodSea", 16, 37194, 20116)).exists()


def test_noise_outside_advertised_extent_does_not_fetch_or_write(monkeypatch):
    monkeypatch.setattr(tiles, "_fetch_metatile", lambda *a: pytest.fail("out-of-coverage request"))
    # Daugavpils is within Latvia, outside all four official noise extents.
    import math

    z = 14
    x = int((26.53 + 180) / 360 * 2**z)
    y = int((1 - math.asinh(math.tan(math.radians(55.88))) / math.pi) / 2 * 2**z)
    for kind in tiles.COVERAGE:
        data, _ = tiles.tile(kind, z, x, y)
        assert data == tiles._EMPTY
    assert not list(tiles.ROOT.rglob("*.png"))


def test_async_cancellation_does_not_cancel_shared_neighbor(monkeypatch):
    import asyncio

    entered = threading.Event()
    finish = threading.Event()
    calls = []

    def fetch(*args):
        calls.append(1)
        entered.set()
        assert finish.wait(3)
        return png(size=(512, 512))

    monkeypatch.setattr(tiles, "_fetch_metatile", fetch)

    async def scenario():
        a = asyncio.create_task(tiles.get_tile("floodSea", 16, 37192, 20116))
        b = asyncio.create_task(tiles.get_tile("floodSea", 16, 37193, 20117))
        try:
            assert await asyncio.to_thread(entered.wait, 1)
            a.cancel()
            with pytest.raises(asyncio.CancelledError):
                await a
            finish.set()
            assert (await asyncio.wait_for(b, 2)).status_code == 200
        finally:
            finish.set()

    asyncio.run(scenario())
    assert len(calls) == 1


def test_pending_context_requests_do_not_exhaust_sync_route_workers(monkeypatch):
    import asyncio

    import httpx

    entered = threading.Event()
    finish = threading.Event()

    def fetch(*args):
        entered.set()
        assert finish.wait(4)
        return png(size=(512, 512))

    monkeypatch.setattr(tiles, "_fetch_metatile", fetch)
    app = FastAPI()
    app.include_router(tiles.router)

    @app.get("/sync-health")
    def health():
        return {"ok": True}

    async def scenario():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            pending = [
                asyncio.create_task(
                    client.get(f"/api/v1/map/context/floodSea/16/{37100 + i * 2}/20100.png")
                )
                for i in range(48)
            ]
            try:
                assert await asyncio.to_thread(entered.wait, 1)
                response = await asyncio.wait_for(client.get("/sync-health"), 1)
                assert response.json() == {"ok": True}
            finally:
                finish.set()
            responses = await asyncio.gather(*pending)
            assert all(r.status_code == 200 for r in responses)

    asyncio.run(scenario())


def test_rural_layers_share_the_store_but_not_the_country_preparation():
    for kind in ("melioration", "fieldBlocks", "declaredFields"):
        assert kind in tiles.LAYERS and kind not in tiles.NATIONAL_LAYERS
    url = tiles._url("melioration", (1, 2, 3, 4))
    query = parse_qs(urlsplit(url).query)
    # Our own transparent style replaces the provider's opaque grey catchments.
    assert (
        "zmni_catchment" not in query["LAYERS"][0] and "zmni_drain_system" in query["SLD_BODY"][0]
    )
    assert "SLD_BODY" not in parse_qs(urlsplit(tiles._url("fieldBlocks", (1, 2, 3, 4))).query)


def test_lad_overview_renders_native_detail_and_keeps_hairlines(monkeypatch):
    from io import BytesIO

    from PIL import Image, ImageDraw

    from atlas.maps.context import tiles

    requested = {}

    def fake_download(kind, bounds, width, height, timeout, budget):
        requested["size"] = (width, height)
        image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        ImageDraw.Draw(image).line(
            (0, width // 2, width, width // 2), fill=(255, 230, 0, 255), width=1
        )
        output = BytesIO()
        image.save(output, "PNG")
        return output.getvalue()

    monkeypatch.setattr(tiles, "_download", fake_download)
    data = tiles._fetch_overview("fieldBlocks", 12, tiles.block_bounds(12, 2300, 1200, 2301, 1201))
    assert requested["size"] == (2048, 2048)  # zoom-14 detail for a zoom-12 metatile
    with Image.open(BytesIO(data)) as image:
        assert image.size == (512, 512)
        assert max(image.getchannel("A").getdata()) >= 100  # the line survives shrinking


def test_lad_overview_refuses_zooms_beyond_the_pixel_budget():
    import pytest

    from atlas.maps.context import tiles

    with pytest.raises(ValueError):
        tiles._fetch_overview("fieldBlocks", 10, tiles.block_bounds(10, 575, 300, 576, 301))


def test_stored_tiles_are_keyed_by_the_requested_layer_definition():
    import hashlib
    import json

    from atlas.maps.context.rural_layers import NATIVE_ZOOM
    from atlas.maps.context.rural_layers import STYLES as RURAL_STYLES

    for kind in ("noiseRiga", "noiseRigaNight", "melioration", "fieldBlocks"):
        definition = [
            tiles.GATEWAY_URL,
            *tiles.LAYERS[kind],
            RURAL_STYLES.get(kind),
            NATIVE_ZOOM.get(kind),
        ]
        digest = hashlib.sha256(json.dumps(definition).encode()).hexdigest()[:12]
        assert (
            tiles.tile_path((kind, 12, 2324, 1253))
            == tiles.ROOT / f"{kind}-{digest}" / "12" / "2324" / "1253.png"
        )
    # Same endpoint, different source layer id: never the same stored image.
    assert tiles.layer_dir("noiseRiga") != tiles.layer_dir("noiseRigaNight")
