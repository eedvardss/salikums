"""Disk-persistent cache for the VersaTiles satellite imagery used by Foto karte.

The upstream tile host answers in 200-600 ms per tile. After the first request
every tile is served from this machine in about a millisecond, across browser
cache clears and restarts. Only the fixed upstream template is reachable and
only integer tile coordinates are accepted; this is not a general proxy.

The imagery is a fixed 2016-2018 cycle, so stored tiles never need refreshing.
A tile the source does not have (404) is remembered as an empty file for
``MISSING_DAYS``, so it is not asked for again after a restart. The store is
bounded by ``ATLAS_MAP_PHOTO_CACHE_GB`` (24).
"""

import threading
import time
from contextlib import suppress
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from .crawler import USER_AGENT
from .map_cache import GIB, ByteLRU, env_number, write_atomic
from .map_tiles import valid_tile

try:
    import httpx
except ImportError:  # keep the base installation importable
    httpx = None

router = APIRouter()
ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / ".runtime" / "photo-tiles"
UPSTREAM = "https://tiles.versatiles.org/tiles/satellite/{z}/{x}/{y}"
MAX_ZOOM = 17
DISK_LIMIT = int(env_number("ATLAS_MAP_PHOTO_CACHE_GB", 24) * GIB)
MISSING_DAYS = 30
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
        headers={"User-Agent": USER_AGENT},
    )
    if httpx
    else None
)
_UPSTREAM_SLOTS = threading.BoundedSemaphore(12)
_FLIGHTS: dict[str, threading.Event] = {}
_FLIGHT_LOCK = threading.Lock()
_MEMORY = ByteLRU(max_bytes=192 * 1024**2)
_MISSING: dict[str, float] = {}
_last_trim = 0.0


def tile_path(z: int, x: int, y: int) -> Path:
    return CACHE / str(z) / str(x) / f"{y}.webp"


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


_NOT_STORED = object()


def _stored_tile(key: str, path: Path):
    """Tile bytes from memory or disk, None for a remembered source 404, else ``_NOT_STORED``."""
    body = _MEMORY.get(key)
    if body is not None:
        return body
    try:
        body = path.read_bytes()
        if not body and time.time() - path.stat().st_mtime < MISSING_DAYS * 86400:
            return None  # Remembered source 404.
    except FileNotFoundError:
        body = None
    if body:
        _MEMORY.put(key, body)
        return body
    if _MISSING.get(key, 0) > time.monotonic():
        return None
    return _NOT_STORED


def _join_flight(key: str) -> tuple[threading.Event, bool]:
    """The in-flight request event for ``key`` and whether this caller started it."""
    with _FLIGHT_LOCK:
        flight = _FLIGHTS.get(key)
        owner = flight is None
        if owner:
            flight = _FLIGHTS[key] = threading.Event()
    return flight, owner


def _await_flight(key: str, path: Path, flight: threading.Event) -> bytes | None:
    """Wait for another caller's upstream request and read what it stored."""
    flight.wait(20)
    try:
        return path.read_bytes() or None
    except FileNotFoundError:
        if _MISSING.get(key, 0) > time.monotonic():
            return None
        raise RuntimeError("photo tile unavailable") from None


def _remember_missing(key: str, path: Path):
    if len(_MISSING) > 50_000:
        _MISSING.clear()
    _MISSING[key] = time.monotonic() + 3600
    with suppress(OSError):
        write_atomic(path, b"")


def _download_tile(z: int, x: int, y: int, key: str, path: Path) -> bytes | None:
    """One upstream request; a WebP is stored on disk and in memory, a 404 is remembered."""
    with _UPSTREAM_SLOTS:
        response = _client.get(UPSTREAM.format(z=z, x=x, y=y))
    if response.status_code == 404:
        _remember_missing(key, path)
        return None
    if response.status_code != 200 or response.content[:4] != b"RIFF":
        raise RuntimeError(f"photo upstream HTTP {response.status_code}")
    body = response.content
    write_atomic(path, body)
    _MEMORY.put(key, body)
    return body


def fetch_tile(z: int, x: int, y: int) -> bytes | None:
    """Return tile bytes, None for a source 404, raise for upstream failure.

    Concurrent callers for the same tile share one upstream request.
    """
    key = f"{z}/{x}/{y}"
    path = tile_path(z, x, y)
    stored = _stored_tile(key, path)
    if stored is not _NOT_STORED:
        return stored
    if _client is None:
        raise RuntimeError("httpx is required for photo tile caching")
    flight, owner = _join_flight(key)
    if not owner:
        return _await_flight(key, path, flight)
    try:
        return _download_tile(z, x, y, key, path)
    finally:
        with _FLIGHT_LOCK:
            _FLIGHTS.pop(key, None)
        flight.set()


@router.get("/api/v1/map/photo/{z}/{x}/{y}.webp")
def photo_tile(z: int, x: int, y: int):
    if not valid_tile(z, x, y, 0, MAX_ZOOM):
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
