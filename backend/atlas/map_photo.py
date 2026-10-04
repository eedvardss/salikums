"""Disk-persistent cache for the VersaTiles satellite imagery used by Foto karte.

The upstream tile host answers in 200-600 ms per tile. After the first request
every tile is served from this machine in about a millisecond, across browser
cache clears and restarts. Only the fixed upstream template is reachable and
only integer tile coordinates are accepted; this is not a general proxy.
"""
from collections import OrderedDict
from pathlib import Path
import os
import threading
import time

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

try:
    import httpx
except ImportError:  # keep the base installation importable
    httpx = None

router = APIRouter()
ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / ".runtime" / "photo-tiles"
UPSTREAM = "https://tiles.versatiles.org/tiles/satellite/{z}/{x}/{y}"
MAX_ZOOM = 17
DISK_LIMIT = 24 * 1024**3
HEADERS = {
    # Imagery changes rarely; a week in browsers, and stale copies stay usable.
    "Cache-Control": "public, max-age=604800, stale-while-revalidate=2592000",
    "X-Content-Type-Options": "nosniff",
}

_client = (
    httpx.Client(
        follow_redirects=False,
        timeout=httpx.Timeout(8, connect=3, pool=4),
        limits=httpx.Limits(max_connections=16, max_keepalive_connections=16),
        headers={"User-Agent": "salikums-photo-cache/1.0 (+local tile cache)"},
    )
    if httpx
    else None
)
_UPSTREAM_SLOTS = threading.BoundedSemaphore(12)
_FLIGHTS: dict[str, threading.Event] = {}
_FLIGHT_LOCK = threading.Lock()
_MEMORY: OrderedDict[str, bytes] = OrderedDict()
_MEMORY_BYTES = 0
_MEMORY_LIMIT = 192 * 1024**2
_MEMORY_LOCK = threading.Lock()
_MISSING: dict[str, float] = {}
_last_trim = 0.0


def tile_path(z: int, x: int, y: int) -> Path:
    return CACHE / str(z) / str(x) / f"{y}.webp"


def _remember(key: str, body: bytes):
    global _MEMORY_BYTES
    with _MEMORY_LOCK:
        old = _MEMORY.pop(key, None)
        if old is not None:
            _MEMORY_BYTES -= len(old)
        _MEMORY[key] = body
        _MEMORY_BYTES += len(body)
        while _MEMORY_BYTES > _MEMORY_LIMIT and _MEMORY:
            _, dropped = _MEMORY.popitem(last=False)
            _MEMORY_BYTES -= len(dropped)


def _recall(key: str):
    with _MEMORY_LOCK:
        body = _MEMORY.get(key)
        if body is not None:
            _MEMORY.move_to_end(key)
        return body


def _trim_disk():
    global _last_trim
    _last_trim = time.monotonic()
    files = []
    total = 0
    for path in CACHE.rglob("*.webp"):
        stat = path.stat()
        files.append((stat.st_atime, stat.st_size, path))
        total += stat.st_size
    if total <= DISK_LIMIT:
        return
    for _, size, path in sorted(files):
        path.unlink(missing_ok=True)
        total -= size
        if total <= DISK_LIMIT * 0.9:
            break


def fetch_tile(z: int, x: int, y: int) -> bytes | None:
    """Return tile bytes, None for a source 404, raise for upstream failure.

    Concurrent callers for the same tile share one upstream request.
    """
    key = f"{z}/{x}/{y}"
    body = _recall(key)
    if body is not None:
        return body
    path = tile_path(z, x, y)
    try:
        body = path.read_bytes()
    except FileNotFoundError:
        body = None
    if body:
        _remember(key, body)
        return body
    if _MISSING.get(key, 0) > time.monotonic():
        return None
    if _client is None:
        raise RuntimeError("httpx is required for photo tile caching")
    with _FLIGHT_LOCK:
        flight = _FLIGHTS.get(key)
        owner = flight is None
        if owner:
            flight = _FLIGHTS[key] = threading.Event()
    if not owner:
        flight.wait(20)
        try:
            return path.read_bytes() or None
        except FileNotFoundError:
            if _MISSING.get(key, 0) > time.monotonic():
                return None
            raise RuntimeError("photo tile unavailable")
    try:
        with _UPSTREAM_SLOTS:
            response = _client.get(UPSTREAM.format(z=z, x=x, y=y))
        if response.status_code == 404:
            if len(_MISSING) > 50_000:
                _MISSING.clear()
            _MISSING[key] = time.monotonic() + 3600
            return None
        if response.status_code != 200 or response.content[:4] != b"RIFF":
            raise RuntimeError(f"photo upstream HTTP {response.status_code}")
        body = response.content
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{threading.get_ident()}.tmp")
        tmp.write_bytes(body)
        os.replace(tmp, path)
        _remember(key, body)
        return body
    finally:
        with _FLIGHT_LOCK:
            _FLIGHTS.pop(key, None)
        flight.set()


@router.get("/api/v1/map/photo/{z}/{x}/{y}.webp")
def photo_tile(z: int, x: int, y: int):
    if not 0 <= z <= MAX_ZOOM or not (0 <= x < 2**z and 0 <= y < 2**z):
        raise HTTPException(404)
    try:
        body = fetch_tile(z, x, y)
    except Exception as exc:
        raise HTTPException(502, "Foto kartes fragments pagaidām nav pieejams") from exc
    if body is None:
        raise HTTPException(404)
    if time.monotonic() - _last_trim > 300:
        threading.Thread(target=_trim_disk, daemon=True).start()
    return Response(body, media_type="image/webp", headers=HEADERS)
