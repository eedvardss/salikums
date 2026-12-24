"""Fixed, bounded anonymous DAP map adapter. Never exposes species observation layers."""

import asyncio
import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
from bisect import bisect_left, bisect_right
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing, suppress
from functools import partial
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request

from fastapi import APIRouter, HTTPException, Query, Response
from PIL import Image, ImageDraw

from ...core.crawler import USER_AGENT
from ...core.paths import RUNTIME
from ..cache import READ_ONLY, ByteLRU, FlightCache, no_redirect_opener, write_atomic
from ..tiles import blank_png, block_bounds, tile_range
from ..tiles import tile_bounds as _bounds

router = APIRouter(prefix="/api/v1/map/nature", tags=["map"])
_BASE = "https://ozols.gov.lv/arcgis/rest/services/OZOLS_DABASDATI_PUB_DATU_APMAINA/MapServer"
# Explicitly exclude species observations, habitats and microreserve attributes.
LAYERS = {"protectedAreas": (4, 4), "natureMonuments": (5, 4), "notableTrees": (7, 4)}
_FIELDS = {
    "protectedAreas": ("OBJECTID", "NAME", "CATEGORY", "SITE_CODE", "AREA_DOC", "ESTABLISH_DATE"),
    "natureMonuments": (
        "OBJECTID",
        "LOCALNAME",
        "CATEGORY",
        "SPECIES_LV",
        "HEIGHT",
        "VOLUME",
        "ATIS_DESCRIPTION",
    ),
    "notableTrees": (
        "OBJECTID",
        "LOCALNAME",
        "SPECIES_LV",
        "HEIGHT",
        "CIRCUMF_1_3",
        "CIRC_LAND1_3",
    ),
}
_MAX_BYTES = 2 * 1024 * 1024
_TTL = 3600
_SLOTS = threading.BoundedSemaphore(6)
_FLIGHT_CACHE = FlightCache(
    256, 24 * 1024 * 1024, _SLOTS, "Dabas datu avots ir aizņemts; mēģiniet vēlreiz", wait=30
)
_CACHE = _FLIGHT_CACHE.items
_FLIGHTS = _FLIGHT_CACHE.flights
# The official renderer suppresses small features at national scales. Keep a
# bounded, geometry-only overview snapshot instead of issuing blank exports.
_DETAIL_ZOOM = {"protectedAreas": 8, "natureMonuments": 12, "notableTrees": 13}
_OVERVIEWS = {}
_OVERVIEW_LOCKS = {kind: threading.Lock() for kind in LAYERS}
_OVERVIEW_LIMIT = 60000
_POINT_INDEXES = {}
_OVERVIEW_FETCHED = {}
_OVERVIEW_REFRESHING = set()
_OVERVIEW_RETRY_AFTER = {}
_REFRESH_LOCK = threading.Lock()
_RASTER_SNAPSHOTS = {}
_RASTER_REFRESHING = set()
_RASTER_RETRY_AFTER = {}
_RASTER_LOCK = threading.Lock()
_DETAIL_CACHE = ByteLRU(256, 16 * 1024 * 1024, size=lambda item: len(item[1]))
_DETAIL_FLIGHTS = {}
_DETAIL_RETRY_AFTER = {}
_DETAIL_LOCK = threading.Lock()
_DETAIL_DISK_BYTES = 96 * 1024 * 1024
_DETAIL_DISK_ROWS = 2048
_DETAIL_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="nature-detail")
_LOCAL_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="nature-local")
# Only public, exact point geometries are persisted. Polygon overview centres
# remain overview-only and can never become detailed boundary representations.
_SNAPSHOT_DIR = RUNTIME / "map-nature"
# Latvia's bounding box in Web Mercator, deliberately slightly generous.
_LATVIA = (2320000, 7460000, 3160000, 8010000)


def _in_latvia(bounds):
    west, south, east, north = bounds
    return not (east < _LATVIA[0] or west > _LATVIA[2] or north < _LATVIA[1] or south > _LATVIA[3])


def _point_snapshot_path(kind):
    path = _SNAPSHOT_DIR / (kind + "-v3.json")
    # Existing exact tree snapshots can be reused; never interpret polygon
    # centres as exact point sources.
    if not path.exists() and kind == "notableTrees":
        path = _SNAPSHOT_DIR / (kind + "-v2.json")
    return path


def _snapshot_age(raw):
    """Seconds since the snapshot's finite fetch timestamp; None when unusable or in the future."""
    fetched = raw["fetched_at"]
    if (
        isinstance(fetched, bool)
        or not isinstance(fetched, (int, float))
        or not math.isfinite(fetched)
    ):
        return None
    age = time.time() - fetched
    return None if age < 0 else age


def _point_snapshot_matches(path, raw, kind):
    """A bounded point list; v3 snapshots must also name this layer's source and representation."""
    if not isinstance(raw["points"], list) or len(raw["points"]) > _OVERVIEW_LIMIT:
        return False
    if not path.name.endswith("-v3.json"):
        return True
    return raw.get("source") == f"{_BASE}/{LAYERS[kind][0]}" and raw.get("representation") == (
        "exact-points" if kind == "notableTrees" else "overview-centres"
    )


def _read_point_snapshot(kind):
    try:
        path = _point_snapshot_path(kind)
        if path.stat().st_size > 4 * 1024 * 1024:
            return None
        raw = json.loads(path.read_bytes())
        age = _snapshot_age(raw)
        if age is None or not _point_snapshot_matches(path, raw, kind):
            return None
        points = tuple(
            _representative_point({"x": point[0], "y": point[1]})
            for point in raw["points"]
            if len(point) == 2
        )
        if len(points) != len(raw["points"]):
            return None
        _OVERVIEW_FETCHED[kind] = raw["fetched_at"]
        return time.monotonic() + _TTL - age, points
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None


def _write_point_snapshot(kind, points, fetched_at=None):
    snapshot = {
        "fetched_at": time.time() if fetched_at is None else fetched_at,
        "points": points,
        "source": f"{_BASE}/{LAYERS[kind][0]}",
        "representation": "exact-points" if kind == "notableTrees" else "overview-centres",
    }
    with suppress(OSError):
        write_atomic(
            _SNAPSHOT_DIR / (kind + "-v3.json"),
            json.dumps(snapshot, separators=(",", ":"), allow_nan=False),
        )


def _schedule_overview_refresh(kind):
    with _REFRESH_LOCK:
        if kind in _OVERVIEW_REFRESHING or _OVERVIEW_RETRY_AFTER.get(kind, 0) > time.monotonic():
            return
        _OVERVIEW_REFRESHING.add(kind)

    def refresh():
        try:
            _load_overview_points(kind)
        except Exception:  # noqa: BLE001 - a failed refresh keeps the last good data
            # A failed/incomplete refresh never evicts the previous complete set.
            with _REFRESH_LOCK:
                _OVERVIEW_RETRY_AFTER[kind] = time.monotonic() + 60
        finally:
            with _REFRESH_LOCK:
                _OVERVIEW_REFRESHING.discard(kind)

    threading.Thread(target=refresh, name=f"nature-refresh-{kind}", daemon=True).start()


def _overview_points(kind):
    _kind(kind)
    cached = _OVERVIEWS.get(kind)
    if cached is None:
        # File parsing is cheap, but ensure simultaneous first tiles don't all
        # parse the same country snapshot independently.
        with _OVERVIEW_LOCKS[kind]:
            cached = _OVERVIEWS.get(kind)
            if cached is None:
                cached = _read_point_snapshot(kind)
                if cached:
                    _OVERVIEWS[kind] = cached
    if cached:
        if cached[0] <= time.monotonic():
            _schedule_overview_refresh(kind)
        return cached[1]
    # First bootstrap only. Normal serving and restarts load persistent data.
    return _load_overview_points(kind, only_if_missing=True)


def overview_status(kind):
    _kind(kind)
    fetched = _OVERVIEW_FETCHED.get(kind)
    return {
        "available": kind in _OVERVIEWS,
        "fetchedAt": fetched,
        "stale": fetched is not None and time.time() - fetched >= _TTL,
        "refreshing": kind in _OVERVIEW_REFRESHING,
        "representation": "exact-points" if kind == "notableTrees" else "overview-centres",
    }


def warm_overview(kind, force=False):
    """Adopt a fresh disk snapshot of one point layer unless forced, else reload it from the source."""
    disk = _read_point_snapshot(kind)
    if disk and not force and disk[0] > time.monotonic():
        _OVERVIEWS[kind] = disk
        return disk[1]
    return _load_overview_points(kind)


_HTTP = no_redirect_opener("Unexpected provider redirect")


def _download(url: str) -> bytes:
    with _HTTP.open(Request(url, headers={"User-Agent": USER_AGENT}), timeout=7) as reply:
        data = reply.read(_MAX_BYTES + 1)
    if len(data) > _MAX_BYTES:
        raise ValueError("Provider response too large")
    return data


def _cached(key: str, load, *, use_slots: bool = True) -> bytes:
    return _FLIGHT_CACHE.get(key, _TTL, load, use_slots)


def _kind(kind: str):
    if kind not in LAYERS:
        raise HTTPException(404, "Nezināms dabas slānis")
    return LAYERS[kind]


def _tile(kind: str, z: int, x: int, y: int):
    _layer, _ = _kind(kind)
    bounds = _bounds(z, x, y)
    if not _in_latvia(bounds):
        return blank_png()
    if kind == "notableTrees" or z < _DETAIL_ZOOM[kind]:
        return _overview_tile(kind, bounds)
    local = _local_raster_tile(kind, z, x, y)
    if local is not None:
        return local
    _fetched, data = _detail_metatile(kind, z, x - x % 2, y - y % 2)
    return _crop_detail(data, x % 2, y % 2)


def _representative_point(geometry):
    """Generalized polygon centre is for overview markers, never hit testing."""
    if not isinstance(geometry, dict):
        raise ValueError("Invalid overview geometry")
    if "x" in geometry and "y" in geometry:
        point = (geometry["x"], geometry["y"])
    else:
        rings = geometry.get("rings")
        if (
            not isinstance(rings, list)
            or not rings
            or not isinstance(rings[0], list)
            or not rings[0]
        ):
            raise ValueError("Invalid overview rings")
        vertices = rings[0]
        if len(vertices) > 10000:
            raise ValueError("Overview geometry exceeds budget")
        for vertex in vertices:
            if (
                not isinstance(vertex, list)
                or len(vertex) != 2
                or any(
                    isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                    for v in vertex
                )
            ):
                raise ValueError("Invalid overview vertex")
        # A bounding-box centre is stable for small, possibly simplified rings.
        point = (
            (min(v[0] for v in vertices) + max(v[0] for v in vertices)) / 2,
            (min(v[1] for v in vertices) + max(v[1] for v in vertices)) / 2,
        )
    if any(
        isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
        for v in point
    ):
        raise ValueError("Invalid overview coordinates")
    if not (2200000 <= point[0] <= 3300000 and 7300000 <= point[1] <= 8200000):
        raise ValueError("Overview outside Latvia")
    return point


def _load_overview_points(kind, *, only_if_missing=False):
    lock = _OVERVIEW_LOCKS[kind]
    if not lock.acquire(timeout=25):
        raise HTTPException(503, "Dabas pārskats vēl tiek ielādēts")
    try:
        cached = _OVERVIEWS.get(kind)
        if only_if_missing and cached:
            return cached[1]
        layer, _ = _kind(kind)
        return _fetch_overview_points(kind, layer)
    finally:
        lock.release()


def _overview_params(kind, offset):
    params = {
        "f": "json",
        "where": "1=1",
        "outFields": "OBJECTID",
        "returnGeometry": "true",
        "outSR": 3857,
        "maxAllowableOffset": 2500,
        "geometryPrecision": 0,
        "resultRecordCount": 3000,
        "resultOffset": offset,
        "orderByFields": "OBJECTID ASC",
    }
    if kind == "notableTrees":
        # Point geometry is already cheap. Preserve exact source positions
        # at building zoom rather than rounding them for an overview.
        params.pop("maxAllowableOffset")
        params.pop("geometryPrecision")
    return params


def _overview_features(raw):
    features = raw.get("features") if isinstance(raw, dict) else None
    if not isinstance(features, list) or "error" in raw or len(features) > 3000:
        raise ValueError("Invalid overview response")
    return features


def _page_points(kind, features, seen):
    """Representative points of one page; object ids must be new integers."""
    points = []
    for feature in features:
        object_id = feature.get("attributes", {}).get("OBJECTID")
        if isinstance(object_id, bool) or not isinstance(object_id, int) or object_id in seen:
            raise ValueError("Unstable overview pagination")
        seen.add(object_id)
        geometry = feature.get("geometry")
        if geometry is None:
            continue
        if kind == "notableTrees" and (
            not isinstance(geometry, dict) or "x" not in geometry or "y" not in geometry
        ):
            raise ValueError("Tree source must contain exact point geometry")
        points.append(_representative_point(geometry))
    return points


def _store_overview(kind, result):
    fetched = time.time()
    _write_point_snapshot(kind, result, fetched)
    _OVERVIEWS[kind] = (time.monotonic() + _TTL, result)
    _OVERVIEW_FETCHED[kind] = fetched
    _OVERVIEW_RETRY_AFTER.pop(kind, None)
    _POINT_INDEXES.pop(kind, None)
    return result


def _fetch_overview_points(kind, layer):
    """Page through the whole layer within the deadline and publish the points."""
    points, seen = [], set()
    deadline = time.monotonic() + 20
    for offset in range(0, _OVERVIEW_LIMIT, 3000):
        if time.monotonic() > deadline:
            raise ValueError("Overview source deadline exceeded")
        raw = json.loads(
            _download(f"{_BASE}/{layer}/query?{urlencode(_overview_params(kind, offset))}")
        )
        features = _overview_features(raw)
        points.extend(_page_points(kind, features, seen))
        if not raw.get("exceededTransferLimit"):
            return _store_overview(kind, tuple(points))
        if not features:
            raise ValueError("Incomplete overview response")
    raise ValueError("Overview source exceeds feature budget")


def _detail_key(kind, z, x, y):
    return f"{kind}:{z}:{x}:{y}:native-v1"


def _read_detail_disk(key):
    path = _SNAPSHOT_DIR / "detail-native-v1.sqlite"
    if not path.exists():
        return None
    try:
        with READ_ONLY.connect(path, timeout=0.25) as db:
            row = db.execute("SELECT fetched,png FROM tiles WHERE key=?", (key,)).fetchone()
        if (
            row
            and math.isfinite(row[0])
            and 0 <= row[0] <= time.time()
            and len(row[1]) <= _MAX_BYTES
        ):
            with Image.open(BytesIO(row[1])) as image:
                if image.format != "PNG" or image.size != (512, 512):
                    return None
                image.verify()
            return row[0], row[1]
    except (OSError, ValueError, sqlite3.Error):
        pass
    return None


def _write_detail_disk(key, fetched, data):
    try:
        _SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(_SNAPSHOT_DIR / "detail-native-v1.sqlite", timeout=1)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
            db.execute(
                "CREATE TABLE IF NOT EXISTS tiles(key TEXT PRIMARY KEY,fetched REAL NOT NULL,png BLOB NOT NULL)"
            )
            db.execute("CREATE INDEX IF NOT EXISTS tile_age ON tiles(fetched)")
            db.execute("INSERT OR REPLACE INTO tiles VALUES(?,?,?)", (key, fetched, data))
            count, size = db.execute(
                "SELECT COUNT(*),COALESCE(SUM(length(png)),0) FROM tiles"
            ).fetchone()
            if count > _DETAIL_DISK_ROWS or size > _DETAIL_DISK_BYTES:
                for old, byte_count in db.execute(
                    "SELECT key,length(png) FROM tiles ORDER BY fetched"
                ).fetchall():
                    if count <= _DETAIL_DISK_ROWS and size <= _DETAIL_DISK_BYTES:
                        break
                    db.execute("DELETE FROM tiles WHERE key=?", (old,))
                    count -= 1
                    size -= byte_count
            db.commit()
    except (OSError, sqlite3.Error):
        # Cache permissions/full disks do not invalidate a successful provider image.
        pass


def _remember_detail(key, item):
    _DETAIL_CACHE.put(key, item)


def _download_detail(kind, z, x, y):
    layer, _ = _kind(kind)
    bounds = block_bounds(z, x, y, x + 1, y + 1)
    # Same geographic pixel size as four independent native z tiles. No
    # resampling, zoom substitution, overview interpolation or blurry upscaling.
    params = {
        "f": "image",
        "bbox": ",".join(map(str, bounds)),
        "bboxSR": 3857,
        "imageSR": 3857,
        "size": "512,512",
        "format": "png32",
        "transparent": "true",
        "layers": f"show:{layer}",
    }
    data = _download(f"{_BASE}/export?{urlencode(params)}")
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.size != (512, 512):
            raise ValueError("Invalid native detail image")
        image.verify()
    return data


def _run_detail_load(kind, z, x, y, key, future):
    try:
        data = _download_detail(kind, z, x, y)
        item = (time.time(), data)
        _write_detail_disk(key, *item)
        _remember_detail(key, item)
        with _DETAIL_LOCK:
            _DETAIL_RETRY_AFTER.pop(key, None)
        future.set_result(item)
    except Exception as exc:  # noqa: BLE001 - the failure is handed to the waiting request
        with _DETAIL_LOCK:
            _DETAIL_RETRY_AFTER[key] = time.monotonic() + 60
            while len(_DETAIL_RETRY_AFTER) > 512:
                _DETAIL_RETRY_AFTER.pop(next(iter(_DETAIL_RETRY_AFTER)))
        future.set_exception(exc)
    finally:
        with _DETAIL_LOCK:
            _DETAIL_FLIGHTS.pop(key, None)


def _begin_detail_load(kind, z, x, y, *, refresh=False):
    key = _detail_key(kind, z, x, y)
    with _DETAIL_LOCK:
        future = _DETAIL_FLIGHTS.get(key)
        if future is not None:
            return future
        cached = _DETAIL_CACHE.get(key)
        if cached and time.time() - cached[0] < _TTL:
            future = Future()
            future.set_result(cached)
            return future
        if _DETAIL_RETRY_AFTER.get(key, 0) > time.monotonic():
            if refresh:
                return None
            raise HTTPException(502, "DAP kartes avots pašlaik nav pieejams")
        if len(_DETAIL_FLIGHTS) >= 64:
            if refresh:
                return None
            raise HTTPException(503, "Dabas datu avots ir aizņemts; mēģiniet vēlreiz")
        future = _DETAIL_FLIGHTS[key] = Future()
    _DETAIL_POOL.submit(_run_detail_load, kind, z, x, y, key, future)
    return future


def _schedule_detail_refresh(kind, z, x, y):
    _begin_detail_load(kind, z, x, y, refresh=True)


def _detail_cached_item(kind, z, x, y):
    key = _detail_key(kind, z, x, y)
    item = _DETAIL_CACHE.get(key)
    if item is None:
        item = _read_detail_disk(key)
        if item:
            _remember_detail(key, item)
    if item and time.time() - item[0] >= _TTL:
        _schedule_detail_refresh(kind, z, x, y)
    return item


def _detail_metatile(kind, z, x, y):
    item = _detail_cached_item(kind, z, x, y)
    return item if item else _begin_detail_load(kind, z, x, y).result(timeout=30)


def _crop_detail(data, dx, dy):
    with Image.open(BytesIO(data)) as image:
        cropped = image.crop((dx * 256, dy * 256, (dx + 1) * 256, (dy + 1) * 256))
        out = BytesIO()
        cropped.save(out, "PNG")
    return out.getvalue()


def _raster_meta_identifies(meta, kind, z):
    return (
        meta.get("source") == _BASE + "/export"
        and meta.get("kind") == kind
        and meta.get("z") == z
        and bool(re.fullmatch(r"[a-f0-9]{16}", meta.get("generation", "")))
    )


def _raster_meta_fetched_ok(meta):
    return (
        isinstance(meta.get("fetched_at"), (int, float))
        and math.isfinite(meta["fetched_at"])
        and 0 <= meta["fetched_at"] <= time.time()
    )


def _raster_meta_extent_ok(meta, z):
    """Integer tile bounds inside zoom ``z``, spanning fewer than 12 tiles each way."""
    for name in ("minX", "maxX", "minY", "maxY"):
        if (
            isinstance(meta.get(name), bool)
            or not isinstance(meta.get(name), int)
            or not 0 <= meta[name] < 2**z
        ):
            return False
    return 0 <= meta["maxX"] - meta["minX"] < 12 and 0 <= meta["maxY"] - meta["minY"] < 12


def _raster_snapshot(kind, z):
    key = (kind, z)
    if key in _RASTER_SNAPSHOTS:
        return _RASTER_SNAPSHOTS[key]
    if key != ("protectedAreas", 8):
        return None
    try:
        path = _SNAPSHOT_DIR / "protectedAreas-z8-v1.json"
        if path.stat().st_size > 4096:
            return None
        meta = json.loads(path.read_bytes())
        if not (
            _raster_meta_identifies(meta, kind, z)
            and _raster_meta_fetched_ok(meta)
            and _raster_meta_extent_ok(meta, z)
        ):
            return None
        _RASTER_SNAPSHOTS[key] = meta
        return meta
    except (OSError, ValueError, KeyError, TypeError):
        return None


def warm_protected_raster(force=False):
    """The protected-area raster metadata, re-prepared when missing, stale or forced."""
    existing = _raster_snapshot("protectedAreas", 8)
    if existing and not force and time.time() - existing["fetched_at"] < _TTL:
        return existing
    return prepare_protected_raster()


def prepare_protected_raster():
    """One exact-grid official export, split into z8 tiles without resampling."""
    z = 8
    xs, ys = tile_range(20.8, 55.5, 28.4, 58.2, z)
    minx, maxx, miny, maxy = xs.start, xs.stop - 1, ys.start, ys.stop - 1
    bbox = block_bounds(z, minx, miny, maxx, maxy)
    width, height = (maxx - minx + 1) * 256, (maxy - miny + 1) * 256
    params = {
        "f": "image",
        "bbox": ",".join(map(str, bbox)),
        "bboxSR": 3857,
        "imageSR": 3857,
        "size": f"{width},{height}",
        "format": "png32",
        "transparent": "true",
        "layers": "show:4",
    }
    raw = _download(f"{_BASE}/export?{urlencode(params)}")
    generation = hashlib.sha256(raw).hexdigest()[:16]
    with Image.open(BytesIO(raw)) as image:
        if image.format != "PNG" or image.size != (width, height):
            raise ValueError("Invalid national protected-area export")
        atlas = image.convert("RGBA")
    _SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="raster-stage-", dir=_SNAPSHOT_DIR))
    try:
        for x in range(minx, maxx + 1):
            for y in range(miny, maxy + 1):
                left, top = (x - minx) * 256, (y - miny) * 256
                atlas.crop((left, top, left + 256, top + 256)).save(stage / f"{x}-{y}.png", "PNG")
        destination = _SNAPSHOT_DIR / f"protectedAreas-z8-{generation}"
        if destination.exists():
            shutil.rmtree(stage)
        else:
            os.replace(stage, destination)
        meta = {
            "source": _BASE + "/export",
            "kind": "protectedAreas",
            "z": 8,
            "generation": generation,
            "fetched_at": time.time(),
            "minX": minx,
            "maxX": maxx,
            "minY": miny,
            "maxY": maxy,
            "tileCount": (maxx - minx + 1) * (maxy - miny + 1),
        }
        write_atomic(
            _SNAPSHOT_DIR / "protectedAreas-z8-v1.json", json.dumps(meta, separators=(",", ":"))
        )
        _RASTER_SNAPSHOTS[("protectedAreas", 8)] = meta
        return meta
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def _schedule_raster_refresh():
    key = ("protectedAreas", 8)
    with _RASTER_LOCK:
        if key in _RASTER_REFRESHING or _RASTER_RETRY_AFTER.get(key, 0) > time.monotonic():
            return
        _RASTER_REFRESHING.add(key)

    def refresh():
        try:
            prepare_protected_raster()
        except Exception:  # noqa: BLE001 - a failed refresh keeps the last good data
            _RASTER_RETRY_AFTER[key] = time.monotonic() + 60
        finally:
            with _RASTER_LOCK:
                _RASTER_REFRESHING.discard(key)

    threading.Thread(target=refresh, name="nature-raster-refresh", daemon=True).start()


def _local_raster_tile(kind, z, x, y):
    meta = _raster_snapshot(kind, z)
    if not meta or not (meta["minX"] <= x <= meta["maxX"] and meta["minY"] <= y <= meta["maxY"]):
        return None
    path = _SNAPSHOT_DIR / f"protectedAreas-z8-{meta['generation']}" / f"{x}-{y}.png"
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if time.time() - meta["fetched_at"] >= _TTL:
        _schedule_raster_refresh()
    return data


def _overview_tile(kind, bounds):
    west, _south, east, north = bounds
    width = east - west
    image = Image.new("RGBA", (256, 256))
    draw = ImageDraw.Draw(image)
    colors = {
        "protectedAreas": (38, 113, 67, 210),
        "natureMonuments": (70, 120, 43, 220),
        "notableTrees": (34, 121, 76, 210),
    }
    # Rasterise each pixel location only once, keeping dense national views cheap.
    pixels = set()
    points = _overview_points(kind)
    index = _POINT_INDEXES.get(kind)
    if index is None or index[0] is not points:
        ordered = tuple(sorted(points))
        index = (points, ordered, tuple(point[0] for point in ordered))
        _POINT_INDEXES[kind] = index
    # Binary-search the tile's longitude strip instead of scanning 27k trees
    # for every tile on every zoom. Include a symbol-sized tile-edge buffer.
    pad = width * 4 / 256
    candidates = index[1][bisect_left(index[2], west - pad) : bisect_right(index[2], east + pad)]
    radius = 3 if width < 20000 else 1
    for x, y in candidates:
        px, py = round((x - west) / width * 256), round((north - y) / width * 256)
        if -4 <= px <= 260 and -4 <= py <= 260:
            pixels.add((px, py))
    for px, py in pixels:
        color = colors[kind] if radius == 3 else (*colors[kind][:3], 135)
        draw.ellipse(
            (px - radius, py - radius, px + radius, py + radius),
            fill=color,
            outline=(255, 255, 255, 210) if radius == 3 else None,
        )
    out = BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def _tile_version(kind, is_overview, raster, detail):
    if is_overview:
        return _OVERVIEW_FETCHED.get(kind)
    if raster:
        return raster["generation"]
    return detail[0] if detail else "blank"


def _tile_headers(kind, z, raster, detail):
    """Cache and freshness headers for the source that drew the tile."""
    status = overview_status(kind)
    headers = {"Cache-Control": "public, max-age=3600"}
    if kind == "notableTrees" or z < _DETAIL_ZOOM[kind]:
        headers["X-Data-Stale"] = str(status["stale"]).lower()
        if status["fetchedAt"] is not None:
            headers["X-Data-Fetched-At"] = str(status["fetchedAt"])
    elif raster:
        headers["X-Data-Fetched-At"] = str(raster["fetched_at"])
        headers["X-Data-Stale"] = str(time.time() - raster["fetched_at"] >= _TTL).lower()
    elif detail:
        headers["X-Data-Fetched-At"] = str(detail[0])
        headers["X-Data-Stale"] = str(time.time() - detail[0] >= _TTL).lower()
    if headers.get("X-Data-Stale") == "true":
        headers["Cache-Control"] = "public, max-age=60"
    return headers


def nature_tile(kind: str, z: int, x: int, y: int, *, detail_override=None):
    _, minzoom = _kind(kind)
    if not minzoom <= z <= 18 or not 0 <= x < 2**z or not 0 <= y < 2**z:
        raise HTTPException(400, "Nederīga kartes flīze")
    try:
        # Overview downloads are already serialized per source. Do not occupy
        # the detail-export slots while neighbouring tiles await that snapshot.
        is_overview = kind == "notableTrees" or z < _DETAIL_ZOOM[kind]
        in_latvia = _in_latvia(_bounds(z, x, y))
        if is_overview and in_latvia:
            _overview_points(kind)
        raster = _raster_snapshot(kind, z) if not is_overview else None
        if raster and time.time() - raster["fetched_at"] >= _TTL:
            _schedule_raster_refresh()
        detail = None
        if not is_overview and not raster and in_latvia:
            detail = detail_override or _detail_metatile(kind, z, x - x % 2, y - y % 2)
        version = _tile_version(kind, is_overview, raster, detail)
        data = _cached(
            f"tile:{kind}:{version}:{z}:{x}:{y}",
            (lambda: _crop_detail(detail[1], x % 2, y % 2))
            if detail
            else (lambda: _tile(kind, z, x, y)),
            use_slots=False,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "DAP kartes avots pašlaik nav pieejams") from exc
    return Response(data, media_type="image/png", headers=_tile_headers(kind, z, raster, detail))


@router.get("/{kind}/{z}/{x}/{y}.png")
async def nature_tile_route(kind: str, z: int, x: int, y: int):
    _, minzoom = _kind(kind)
    if not minzoom <= z <= 18 or not 0 <= x < 2**z or not 0 <= y < 2**z:
        raise HTTPException(400, "Nederīga kartes flīze")
    loop = asyncio.get_running_loop()
    detail = None
    inside = _in_latvia(_bounds(z, x, y))
    is_detail = kind != "notableTrees" and z >= _DETAIL_ZOOM[kind]
    try:
        raster = (
            await loop.run_in_executor(_LOCAL_POOL, _raster_snapshot, kind, z)
            if is_detail
            else None
        )
        if is_detail and not raster and inside:
            mx, my = x - x % 2, y - y % 2
            detail = await loop.run_in_executor(_LOCAL_POOL, _detail_cached_item, kind, z, mx, my)
            if detail is None:
                future = _begin_detail_load(kind, z, mx, my)
                # Waiting HTTP requests use no AnyIO worker tokens. Cancellation
                # of one tile must not cancel the export its neighbours share.
                detail = await asyncio.wait_for(asyncio.shield(asyncio.wrap_future(future)), 30)
        return await loop.run_in_executor(
            _LOCAL_POOL, partial(nature_tile, kind, z, x, y, detail_override=detail)
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "DAP kartes avots pašlaik nav pieejams") from exc


def _text(value):
    if isinstance(value, str):
        return value.strip()[:500] or None
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return str(value)
    return None


def _inspection(kind: str, lng: float, lat: float):
    layer, _ = _kind(kind)
    x = lng * 20037508.342789244 / 180
    y = math.log(math.tan(math.radians(90 + lat) / 2)) * 6378137
    params = {
        "f": "json",
        "where": "1=1",
        "geometry": f"{x - 15},{y - 15},{x + 15},{y + 15}",
        "geometryType": "esriGeometryEnvelope",
        "inSR": 3857,
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": ",".join(_FIELDS[kind]),
        "returnGeometry": "false",
        "resultRecordCount": 7,
    }
    raw = json.loads(_download(f"{_BASE}/{layer}/query?{urlencode(params)}"))
    if "error" in raw or not isinstance(raw.get("features"), list):
        raise ValueError("Invalid provider features")
    items = []
    for feature in raw["features"][:6]:
        p = feature.get("attributes", {})
        facts = []
        for field, label, unit in [
            ("SPECIES_LV", "Koku suga", ""),
            ("SITE_CODE", "Teritorijas kods", ""),
            ("CATEGORY", "Avota kategorija", ""),
            ("ATIS_DESCRIPTION", "Aizsardzība", ""),
            ("AREA_DOC", "Platība dokumentos", " ha"),
            ("HEIGHT", "Augstums", " m"),
            ("VOLUME", "Tilpums", " m³"),
            ("CIRCUMF_1_3", "Apkārtmērs no sakņu kakla (1,3 m)", " m"),
            ("CIRC_LAND1_3", "Apkārtmērs virs zemes (1,3 m)", " m"),
        ]:
            value = p.get(field)
            if unit and (not isinstance(value, (int, float)) or value <= 0):
                continue
            text = _text(value)
            if text:
                facts.append({"label": label, "value": text + unit})
        title = (
            _text(p.get("NAME"))
            or _text(p.get("LOCALNAME"))
            or _text(p.get("SPECIES_LV"))
            or "Dabas objekts"
        )
        items.append(
            {"id": f"{kind}-{p.get('OBJECTID', len(items))}", "title": title, "facts": facts}
        )
    return json.dumps(
        {
            "items": items,
            "limited": len(raw["features"]) > 6 or bool(raw.get("exceededTransferLimit")),
        },
        ensure_ascii=False,
    ).encode()


@router.get("/{kind}/inspect")
def nature_inspect(
    kind: str, lng: float = Query(..., ge=20.8, le=28.4), lat: float = Query(..., ge=55.5, le=58.2)
):
    _kind(kind)
    try:
        # Exact coordinates: rounding could change which side of a boundary was clicked.
        data = _cached(f"inspect:{kind}:{lng}:{lat}", lambda: _inspection(kind, lng, lat))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "DAP dati pašlaik nav pieejami") from exc
    return Response(
        data, media_type="application/json", headers={"Cache-Control": "public, max-age=3600"}
    )


@router.get("/{kind}/status")
def nature_snapshot_status(kind: str):
    _kind(kind)
    if kind not in _OVERVIEWS:
        disk = _read_point_snapshot(kind)
        if disk:
            _OVERVIEWS[kind] = disk
    return overview_status(kind)
