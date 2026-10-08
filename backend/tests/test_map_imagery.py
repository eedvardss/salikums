"""Projection and request-budget regression tests; no network or production data."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import math
import threading
import time
from urllib.error import HTTPError

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from atlas import map_imagery as imagery


@pytest.fixture(autouse=True)
def fresh_caches(monkeypatch):
    monkeypatch.setattr(imagery, "_NATIVE_CACHE", imagery._ByteCache(32 * 1024 * 1024, 256))
    monkeypatch.setattr(imagery, "_OUTPUT_CACHE", imagery._ByteCache(16 * 1024 * 1024, 256))
    monkeypatch.setattr(imagery, "_NATIVE_FLIGHTS", imagery._SingleFlight(8))
    monkeypatch.setattr(imagery, "_OUTPUT_FLIGHTS", imagery._SingleFlight(8))


class _Reply(BytesIO):
    def __init__(self, data, url):
        super().__init__(data)
        self.url = url

    def geturl(self):
        return self.url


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
        assert all(abs(a - b) <= 2 for a, b in zip(actual, expected, strict=False)), (actual, expected)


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
    assert len(cache) == 2
    assert cache.get("b") is None


def test_native_concurrent_misses_fetch_once(monkeypatch):
    data = imagery._png(Image.new("RGB", (512, 512), "green"))
    calls = []
    barrier = threading.Barrier(12)

    def open_source(request, timeout):
        calls.append(request.full_url)
        time.sleep(.03)
        return _Reply(data, request.full_url)

    def request(_):
        barrier.wait(timeout=2)
        return imagery._native_tile(9, 42, 63, time.monotonic() + 2)

    monkeypatch.setattr(imagery._HTTP, "open", open_source)
    with ThreadPoolExecutor(max_workers=12) as pool:
        assert list(pool.map(request, range(12))) == [data] * 12
    assert len(calls) == 1
    assert not imagery._NATIVE_FLIGHTS.pending


def test_output_concurrent_misses_render_once_and_keep_headers(monkeypatch):
    calls = []
    barrier = threading.Barrier(12)

    def render(*tile):
        calls.append(tile)
        time.sleep(.03)
        return imagery._EMPTY_TILE

    def request(_):
        barrier.wait(timeout=2)
        return imagery.historical_aerial(*_riga_tile())

    monkeypatch.setattr(imagery, "_render_tile", render)
    with ThreadPoolExecutor(max_workers=12) as pool:
        responses = list(pool.map(request, range(12)))
    assert len(calls) == 1
    assert not imagery._OUTPUT_FLIGHTS.pending
    for response in responses:
        assert response.body == imagery._EMPTY_TILE
        assert response.headers["content-type"] == "image/png"
        assert response.headers["cache-control"] == "public, max-age=86400"
        assert response.headers["x-imagery-vintage"] == "2007-2008"


def test_singleflight_bounds_admission_and_waiter_timeout_does_not_cancel_owner():
    flights = imagery._SingleFlight(1)
    started, release = threading.Event(), threading.Event()

    def produce():
        started.set()
        assert release.wait(timeout=2)
        return b"tile"

    with ThreadPoolExecutor(max_workers=1) as pool:
        owner = pool.submit(flights.run, "a", produce, time.monotonic() + 2)
        try:
            assert started.wait(timeout=2)
            for key in ("a", "b"):
                with pytest.raises(TimeoutError):
                    flights.run(key, lambda: pytest.fail("unexpected owner"), time.monotonic() + .01)
            assert list(flights.pending) == ["a"]
        finally:
            release.set()
        assert owner.result(timeout=2) == b"tile"
    assert not flights.pending
    assert flights.run("b", lambda: b"next", time.monotonic() + 1) == b"next"


def test_singleflight_failed_owner_is_removed_and_retry_succeeds():
    flights = imagery._SingleFlight(1)

    def fail():
        raise TimeoutError("source failed")

    with pytest.raises(TimeoutError, match="source failed"):
        flights.run("a", fail, time.monotonic() + 1)
    assert not flights.pending
    assert flights.run("a", lambda: b"retry", time.monotonic() + 1) == b"retry"


def test_native_404_is_cached_but_other_failures_retry(monkeypatch):
    calls = []

    def open_source(request, timeout):
        calls.append(request.full_url)
        raise HTTPError(request.full_url, 404 if request.full_url.endswith("/1") else 500, "error", {}, None)

    monkeypatch.setattr(imagery._HTTP, "open", open_source)
    for _ in range(2):
        assert imagery._native_tile(9, 42, 1, time.monotonic() + 1) == b""
        with pytest.raises(HTTPError):
            imagery._native_tile(9, 42, 2, time.monotonic() + 1)
    assert len(calls) == 3
    assert imagery._NATIVE_CACHE.get((9, 42, 2)) is None
    assert not imagery._NATIVE_FLIGHTS.pending


@pytest.mark.parametrize("kind", ["oversize", "dimensions", "format", "redirect"])
def test_native_validation_survives_singleflight(monkeypatch, kind):
    if kind == "oversize":
        data = b"x" * (2 * 1024 * 1024 + 1)
    else:
        output = BytesIO()
        Image.new("RGB", (256, 256) if kind == "dimensions" else (512, 512)).save(
            output, format="GIF" if kind == "format" else "PNG")
        data = output.getvalue()

    def open_source(request, timeout):
        assert 0 < timeout <= 4
        return _Reply(data, "https://example.com/tile" if kind == "redirect" else request.full_url)

    monkeypatch.setattr(imagery._HTTP, "open", open_source)
    with pytest.raises(ValueError):
        imagery._native_tile(9, 42, 63, time.monotonic() + 1)
    assert imagery._NATIVE_CACHE.get((9, 42, 63)) is None
    assert not imagery._NATIVE_FLIGHTS.pending


def test_expired_native_deadline_never_fetches(monkeypatch):
    monkeypatch.setattr(imagery._HTTP, "open", lambda *args, **kwargs: pytest.fail("fetched"))
    with pytest.raises(TimeoutError, match="deadline"):
        imagery._native_tile(9, 42, 63, time.monotonic() - 1)


def test_source_fetches_overlap_with_global_bound(monkeypatch):
    # Different adjacent outputs must share the same eight-worker limit.
    lock = threading.Lock()
    all_started = threading.Event()
    release = threading.Event()
    active = peak = 0

    def source(*args):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
            if active == 8:
                all_started.set()
        try:
            assert release.wait(timeout=3)
            return b""
        finally:
            with lock:
                active -= 1

    monkeypatch.setattr(imagery, "_native_tile", source)
    z, x, y = _riga_tile(14)
    with ThreadPoolExecutor(max_workers=8) as pool:
        outputs = [pool.submit(imagery._render_tile, z, x + i, y) for i in range(8)]
        try:
            assert all_started.wait(timeout=3)
            assert peak == 8
        finally:
            release.set()
        for output in outputs:
            image = Image.open(BytesIO(output.result(timeout=3)))
            assert image.getextrema()[3] == (0, 0)
    assert peak == 8


def test_singleflight_shares_failure_with_waiter_and_allows_retry(monkeypatch):
    flights = imagery._SingleFlight(1)
    owner_started, waiter_started, release = threading.Event(), threading.Event(), threading.Event()
    original_future = imagery.Future
    calls = []

    class ObservedFuture(original_future):
        def result(self, timeout=None):
            waiter_started.set()
            return super().result(timeout)

    def fail():
        calls.append(1)
        owner_started.set()
        assert release.wait(timeout=2)
        raise ValueError("invalid source")

    monkeypatch.setattr(imagery, "Future", ObservedFuture)
    with ThreadPoolExecutor(max_workers=2) as pool:
        owner = pool.submit(flights.run, "a", fail, time.monotonic() + 2)
        try:
            assert owner_started.wait(timeout=2)
            waiter = pool.submit(flights.run, "a", fail, time.monotonic() + 2)
            assert waiter_started.wait(timeout=2)
        finally:
            release.set()
        for future in (owner, waiter):
            with pytest.raises(ValueError, match="invalid source"):
                future.result(timeout=2)
    assert calls == [1]
    assert not flights.pending
    assert flights.run("a", lambda: b"recovered", time.monotonic() + 1) == b"recovered"
