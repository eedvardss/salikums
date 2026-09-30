"""Projection and request-budget regression tests; no network or production data."""
from io import BytesIO
import math

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from atlas import map_imagery as imagery


def _riga_tile(z=16):
    return (z, int((24.114 + 180) / 360 * 2**z),
            int((1 - math.asinh(math.tan(math.radians(56.945))) / math.pi) / 2 * 2**z))


def test_invalid_tiles_never_fetch(monkeypatch):
    monkeypatch.setattr(imagery, "_render_tile", lambda *args: (_ for _ in ()).throw(AssertionError("fetched")))
    app = FastAPI()
    app.include_router(imagery.router)
    client = TestClient(app)
    for path in ("5/1/1", "19/1/1", "6/-1/1", "6/64/1", "6/1/64"):
        assert client.get(f"/api/v1/map/imagery/2007-2008/{path}.png").status_code == 400


def test_outside_latvia_never_fetch(monkeypatch):
    monkeypatch.setattr(imagery, "_native_tile", lambda *args: (_ for _ in ()).throw(AssertionError("fetched")))
    image = Image.open(BytesIO(imagery._render_tile(6, 0, 0)))
    assert image.size == (256, 256)
    assert image.getextrema()[3] == (0, 0)


def test_inverse_projection_preserves_source_location(monkeypatch):
    tile = _riga_tile()
    west, south, east, north = imagery._tile_bounds(*tile)
    step = (east - west) / 256
    centre_x, centre_y = imagery._TO_NATIVE.transform((west + east) / 2, (south + north) / 2)
    requests = []

    def color(native_x, native_y):
        return (max(0, min(255, round(128 + (native_x - centre_x) / 4))),
                max(0, min(255, round(128 + (native_y - centre_y) / 4))), 80, 255)

    def source(level, row, col, deadline):
        requests.append((level, row, col))
        resolution = imagery._RESOLUTIONS[level]
        ox = imagery._ORIGIN[0] + col * 512 * resolution
        oy = imagery._ORIGIN[1] - row * 512 * resolution
        image = Image.new("RGBA", (512, 512))
        image.putdata([color(ox + (px + .5) * resolution, oy - (py + .5) * resolution)
                       for py in range(512) for px in range(512)])
        return imagery._png(image)

    monkeypatch.setattr(imagery, "_native_tile", source)
    output = Image.open(BytesIO(imagery._render_tile(*tile)))
    assert 1 <= len(requests) <= 9
    for px, py in ((1, 1), (32, 210), (128, 128), (230, 22), (254, 254)):
        native = imagery._TO_NATIVE.transform(west + (px + .5) * step, north - (py + .5) * step)
        actual, expected = output.getpixel((px, py)), color(*native)
        assert all(abs(a - b) <= 2 for a, b in zip(actual, expected)), (actual, expected)


def test_upstream_failure_is_not_cached_as_empty(monkeypatch):
    tile = _riga_tile(15)
    monkeypatch.setattr(imagery, "_OUTPUT_CACHE", imagery._ByteCache(100000, 4))
    monkeypatch.setattr(imagery, "_native_tile", lambda *args: (_ for _ in ()).throw(TimeoutError("source down")))
    app = FastAPI()
    app.include_router(imagery.router)
    response = TestClient(app).get("/api/v1/map/imagery/2007-2008/%s/%s/%s.png" % tile)
    assert response.status_code == 502
    assert imagery._OUTPUT_CACHE.get(tile) is None


def test_close_zoom_uses_populated_native_levels(monkeypatch):
    levels = []
    data = imagery._png(Image.new("RGBA", (512, 512), (70, 90, 50, 255)))

    def source(level, row, col, deadline):
        levels.append(level)
        return data

    monkeypatch.setattr(imagery, "_native_tile", source)
    output = Image.open(BytesIO(imagery._render_tile(18, 148636, 80371)))
    assert max(levels) == 9
    assert len(levels) <= 9
    assert output.getextrema()[3] == (255, 255)


def test_cache_has_byte_and_entry_limits():
    cache = imagery._ByteCache(5, 2)
    cache.put("a", b"123")
    cache.put("b", b"456")
    assert cache.get("a") is None
    assert cache.get("b") == b"456"
    cache.put("empty1", b"")
    cache.put("empty2", b"")
    assert len(cache.items) == 2
    assert cache.get("b") is None
