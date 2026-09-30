"""Bounded, anonymous LĢIA cycle-3 raster reprojection, never a general proxy.

The provider publishes a 512px EPSG:3059 cache, not Web Mercator XYZ.
Inverse-project a 16px mesh into its native tile mosaic for each 256px output.
See docs/research/photo-map-2026-10-01.md for rights, grid and live evidence.
"""
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from io import BytesIO
import math
import threading
import time
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from PIL import Image
from pyproj import Transformer

router = APIRouter()
_ENDPOINT = "https://wms.lgia.gov.lv/open/rest/services/OPEN_DATA/Ortofoto3_rgb/MapServer/tile"
_ORIGIN = (-5120900.0, 3998100.0)
_RESOLUTIONS = (
    529.1677250021168, 264.5838625010584, 198.43789687579377,
    132.2919312505292, 66.1459656252646, 26.458386250105836,
    13.229193125052918, 6.614596562526459, 2.6458386250105836,
    1.3229193125052918, 0.5291677250021167, 0.26458386250105836,
)
# LODs 10/11 are advertised but return 404 at the verified Riga locations.
# Use the highest verified populated level and overscale it at close zooms.
_MAX_NATIVE_LEVEL = 9
_HALF_WORLD = 20037508.342789244
_TO_NATIVE = Transformer.from_crs(3857, 3059, always_xy=True)
_TO_MERCATOR = Transformer.from_crs(4326, 3857, always_xy=True)
_LATVIA_BOUNDS = (*_TO_MERCATOR.transform(20.9, 55.6), *_TO_MERCATOR.transform(28.3, 58.15))
_WORKERS = threading.BoundedSemaphore(8)
# Across all output requests, at most eight upstream connections are active.
_FETCH_POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="aerial-source")
_TTL = 24 * 60 * 60


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_HTTP = build_opener(_NoRedirect())


class _ByteCache:
    """Thread-safe process-local LRU with both byte and entry limits."""
    def __init__(self, max_bytes: int, max_entries: int):
        self.items = OrderedDict()
        self.size = 0
        self.max_bytes = max_bytes
        self.max_entries = max_entries
        self.lock = threading.Lock()

    def get(self, key):
        with self.lock:
            item = self.items.pop(key, None)
            if item is None:
                return None
            expires, data = item
            if expires <= time.monotonic():
                self.size -= len(data)
                return None
            self.items[key] = item
            return data

    def put(self, key, data: bytes):
        with self.lock:
            previous = self.items.pop(key, None)
            if previous:
                self.size -= len(previous[1])
            self.items[key] = (time.monotonic() + _TTL, data)
            self.size += len(data)
            while self.size > self.max_bytes or len(self.items) > self.max_entries:
                _, (_, removed) = self.items.popitem(last=False)
                self.size -= len(removed)


class _SingleFlight:
    """Share one result per key; bound distinct in-flight work, including failures."""
    def __init__(self, max_entries: int):
        self.max_entries = max_entries
        self.pending = {}
        self.condition = threading.Condition()

    def run(self, key, produce, deadline: float, admission_deadline=None):
        admission_deadline = deadline if admission_deadline is None else admission_deadline
        with self.condition:
            while True:
                future = self.pending.get(key)
                if future is not None:
                    owner = False
                    break
                if len(self.pending) < self.max_entries:
                    future = Future()
                    self.pending[key] = future
                    owner = True
                    break
                remaining = admission_deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Aerial work queue busy")
                self.condition.wait(remaining)
        if not owner:
            return future.result(timeout=max(0, deadline - time.monotonic()))
        try:
            result = produce()
        except BaseException as exc:
            future.set_exception(exc)
            raise
        else:
            future.set_result(result)
            return result
        finally:
            with self.condition:
                del self.pending[key]
                self.condition.notify_all()


_NATIVE_FLIGHTS = _SingleFlight(8)
_OUTPUT_FLIGHTS = _SingleFlight(8)

_NATIVE_CACHE = _ByteCache(32 * 1024 * 1024, 256)
_OUTPUT_CACHE = _ByteCache(16 * 1024 * 1024, 256)


def _png(image: Image.Image) -> bytes:
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


_EMPTY_TILE = _png(Image.new("RGBA", (256, 256)))


def _tile_bounds(z: int, x: int, y: int):
    span = 2 * _HALF_WORLD / (1 << z)
    west = -_HALF_WORLD + x * span
    north = _HALF_WORLD - y * span
    return west, north - span, west + span, north


def _native_tile(level: int, row: int, col: int, deadline: float) -> bytes:
    key = (level, row, col)
    cached = _NATIVE_CACHE.get(key)
    if cached is not None:
        return cached
    return _NATIVE_FLIGHTS.run(key, lambda: _fetch_native_tile(key, deadline), deadline)


def _fetch_native_tile(key, deadline: float) -> bytes:
    # Recheck after acquiring ownership: an earlier owner may have just finished.
    cached = _NATIVE_CACHE.get(key)
    if cached is not None:
        return cached
    level, row, col = key
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Aerial source deadline exceeded")
    request = Request(f"{_ENDPOINT}/{level}/{row}/{col}", headers={
        "User-Agent": "CompanyAtlas/1.0 (historical public aerial map)",
        "Accept": "image/png,image/jpeg",
    })
    try:
        with _HTTP.open(request, timeout=min(4.0, remaining)) as response:
            # A provider redirect must not turn this fixed source into another host.
            if not response.geturl().startswith(_ENDPOINT + "/"):
                raise ValueError("Unexpected aerial source redirect")
            data = response.read(2 * 1024 * 1024 + 1)
        if len(data) > 2 * 1024 * 1024:
            raise ValueError("Aerial source image exceeds size limit")
        with Image.open(BytesIO(data)) as image:
            if image.format not in ("PNG", "JPEG") or image.size != (512, 512):
                raise ValueError("Invalid aerial source image")
            image.verify()
    except HTTPError as exc:
        if exc.code != 404:
            raise
        # A cache tile outside photography coverage is genuinely empty.
        data = b""
    _NATIVE_CACHE.put(key, data)
    return data


def _render_tile(z: int, x: int, y: int) -> bytes:
    west, south, east, north = _tile_bounds(z, x, y)
    lw, ls, le, ln = _LATVIA_BOUNDS
    if east <= lw or west >= le or north <= ls or south >= ln:
        return _EMPTY_TILE
    step = (east - west) / 256

    def project(px, py):
        return _TO_NATIVE.transform(west + px * step, north - py * step)

    # Sample the entire transform mesh, including curved edges, for source bounds.
    coordinates = [(px, py) for py in range(0, 257, 16) for px in range(0, 257, 16)]
    native_x, native_y = _TO_NATIVE.transform(
        [west + px * step for px, _ in coordinates],
        [north - py * step for _, py in coordinates],
    )
    points = list(zip(native_x, native_y))
    min_x = min(p[0] for p in points)
    max_x = max(p[0] for p in points)
    min_y = min(p[1] for p in points)
    max_y = max(p[1] for p in points)
    centre = points[8 * 17 + 8]
    pixel = project(129, 128)
    desired = math.hypot(pixel[0] - centre[0], pixel[1] - centre[1])
    level = min(range(_MAX_NATIVE_LEVEL + 1), key=lambda i: abs(math.log(_RESOLUTIONS[i] / desired)))
    while True:
        resolution = _RESOLUTIONS[level]
        span = resolution * 512
        # One-pixel margin prevents seams from bilinear sampling at tile boundaries.
        col0 = math.floor((min_x - resolution - _ORIGIN[0]) / span)
        col1 = math.floor((max_x + resolution - _ORIGIN[0]) / span)
        row0 = math.floor((_ORIGIN[1] - max_y - resolution) / span)
        row1 = math.floor((_ORIGIN[1] - min_y + resolution) / span)
        count = (col1 - col0 + 1) * (row1 - row0 + 1)
        if count <= 9:
            break
        if level == 0:
            raise ValueError("Aerial request exceeds native tile limit")
        level -= 1

    mosaic = Image.new("RGBA", ((col1 - col0 + 1) * 512, (row1 - row0 + 1) * 512))
    deadline = time.monotonic() + 12
    tiles = [(row, col) for row in range(row0, row1 + 1) for col in range(col0, col1 + 1)]
    futures = [_FETCH_POOL.submit(_native_tile, level, row, col, deadline) for row, col in tiles]
    try:
        for (row, col), future in zip(tiles, futures):
            data = future.result(timeout=max(0, deadline - time.monotonic()))
            if data:
                with Image.open(BytesIO(data)) as source:
                    mosaic.paste(source.convert("RGBA"), ((col - col0) * 512, (row - row0) * 512))
    finally:
        # A failed request must not leave queued work fetching unnecessary tiles.
        for future in futures:
            future.cancel()
    origin_x = _ORIGIN[0] + col0 * span
    origin_y = _ORIGIN[1] - row0 * span

    source_pixels = [((nx - origin_x) / resolution, (origin_y - ny) / resolution)
                     for nx, ny in points]
    mesh = []
    for iy in range(16):
        for ix in range(16):
            # Reuse shared grid vertices. Pillow QUAD order: UL, LL, LR, UR.
            index = iy * 17 + ix
            corners = (index, index + 17, index + 18, index + 1)
            quad = tuple(value for corner in corners for value in source_pixels[corner])
            px, py = ix * 16, iy * 16
            mesh.append(((px, py, px + 16, py + 16), quad))
    return _png(mosaic.transform((256, 256), Image.Transform.MESH, mesh, Image.Resampling.BILINEAR))


@router.get("/api/v1/map/imagery/2007-2008/{z}/{x}/{y}.png")
def historical_aerial(z: int, x: int, y: int):
    if not 6 <= z <= 18 or not 0 <= x < (1 << z) or not 0 <= y < (1 << z):
        raise HTTPException(status_code=400, detail="Invalid historical aerial tile")
    key = (z, x, y)
    data = _OUTPUT_CACHE.get(key)
    if data is None:
        def render():
            if not _WORKERS.acquire(timeout=3):
                raise HTTPException(status_code=503, detail="Aerial map busy", headers={"Retry-After": "2"})
            try:
                cached = _OUTPUT_CACHE.get(key)
                if cached is not None:
                    return cached
                rendered = _render_tile(z, x, y)
                _OUTPUT_CACHE.put(key, rendered)
                return rendered
            except (OSError, ValueError, TimeoutError) as exc:
                raise HTTPException(status_code=502, detail="LĢIA historical aerial map temporarily unavailable") from exc
            finally:
                _WORKERS.release()

        try:
            now = time.monotonic()
            data = _OUTPUT_FLIGHTS.run(key, render, now + 15, admission_deadline=now + 3)
        except TimeoutError as exc:
            raise HTTPException(status_code=503, detail="Aerial map busy", headers={"Retry-After": "2"}) from exc
    return Response(data, media_type="image/png", headers={
        "Cache-Control": "public, max-age=86400",
        "X-Imagery-Vintage": "2007-2008",
        "X-Content-Type-Options": "nosniff",
    })
