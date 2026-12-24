"""National overview of DAP objects as points, kept as a local snapshot.

Notable trees are exact source points. Polygon layers use generalized centres, which are
for overview markers only and never stand in for a detailed boundary.
"""

import json
import math
import threading
import time
from bisect import bisect_left, bisect_right
from contextlib import suppress
from io import BytesIO
from urllib.parse import urlencode

from fastapi import HTTPException
from PIL import Image, ImageDraw

from ..cache import write_atomic
from . import nature_source as source

POINTS = {}  # kind: (monotonic expiry, points)
_LOAD_LOCKS = {kind: threading.Lock() for kind in source.LAYERS}
_MAX_POINTS = 60000
_POINT_INDEXES = {}
FETCHED_AT = {}  # kind: unix time of the source download
_REFRESHING = set()
_RETRY_AFTER = {}
_REFRESH_LOCK = threading.Lock()


def _point_snapshot_path(kind):
    path = source.SNAPSHOT_DIR / (kind + "-v3.json")
    # Existing exact tree snapshots can be reused; never interpret polygon
    # centres as exact point sources.
    if not path.exists() and kind == "notableTrees":
        path = source.SNAPSHOT_DIR / (kind + "-v2.json")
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
    if not isinstance(raw["points"], list) or len(raw["points"]) > _MAX_POINTS:
        return False
    if not path.name.endswith("-v3.json"):
        return True
    return raw.get("source") == f"{source.BASE}/{source.LAYERS[kind][0]}" and raw.get(
        "representation"
    ) == ("exact-points" if kind == "notableTrees" else "overview-centres")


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
        FETCHED_AT[kind] = raw["fetched_at"]
        return time.monotonic() + source.TTL - age, points
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None


def _write_point_snapshot(kind, points, fetched_at=None):
    snapshot = {
        "fetched_at": time.time() if fetched_at is None else fetched_at,
        "points": points,
        "source": f"{source.BASE}/{source.LAYERS[kind][0]}",
        "representation": "exact-points" if kind == "notableTrees" else "overview-centres",
    }
    with suppress(OSError):
        write_atomic(
            source.SNAPSHOT_DIR / (kind + "-v3.json"),
            json.dumps(snapshot, separators=(",", ":"), allow_nan=False),
        )


def _schedule_refresh(kind):
    with _REFRESH_LOCK:
        if kind in _REFRESHING or _RETRY_AFTER.get(kind, 0) > time.monotonic():
            return
        _REFRESHING.add(kind)

    def refresh():
        try:
            _load_points(kind)
        except Exception:  # noqa: BLE001 - a failed refresh keeps the last good data
            # A failed/incomplete refresh never evicts the previous complete set.
            with _REFRESH_LOCK:
                _RETRY_AFTER[kind] = time.monotonic() + 60
        finally:
            with _REFRESH_LOCK:
                _REFRESHING.discard(kind)

    threading.Thread(target=refresh, name=f"nature-refresh-{kind}", daemon=True).start()


def overview_points(kind):
    source.source_layer(kind)
    cached = POINTS.get(kind)
    if cached is None:
        # File parsing is cheap, but ensure simultaneous first tiles don't all
        # parse the same country snapshot independently.
        with _LOAD_LOCKS[kind]:
            cached = POINTS.get(kind)
            if cached is None:
                cached = _read_point_snapshot(kind)
                if cached:
                    POINTS[kind] = cached
    if cached:
        if cached[0] <= time.monotonic():
            _schedule_refresh(kind)
        return cached[1]
    # First bootstrap only. Normal serving and restarts load persistent data.
    return _load_points(kind, only_if_missing=True)


def adopt_snapshot(kind):
    """Load the snapshot from disk, never the network, when nothing is in memory yet."""
    if kind not in POINTS:
        disk = _read_point_snapshot(kind)
        if disk:
            POINTS[kind] = disk


def overview_status(kind):
    source.source_layer(kind)
    fetched = FETCHED_AT.get(kind)
    return {
        "available": kind in POINTS,
        "fetchedAt": fetched,
        "stale": fetched is not None and time.time() - fetched >= source.TTL,
        "refreshing": kind in _REFRESHING,
        "representation": "exact-points" if kind == "notableTrees" else "overview-centres",
    }


def warm_overview(kind, force=False):
    """Adopt a fresh disk snapshot of one point layer unless forced, else reload it from the source."""
    disk = _read_point_snapshot(kind)
    if disk and not force and disk[0] > time.monotonic():
        POINTS[kind] = disk
        return disk[1]
    return _load_points(kind)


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


def _load_points(kind, *, only_if_missing=False):
    lock = _LOAD_LOCKS[kind]
    if not lock.acquire(timeout=25):
        raise HTTPException(503, "Dabas pārskats vēl tiek ielādēts")
    try:
        cached = POINTS.get(kind)
        if only_if_missing and cached:
            return cached[1]
        layer, _ = source.source_layer(kind)
        return _fetch_points(kind, layer)
    finally:
        lock.release()


def _page_params(kind, offset):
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


def _page_features(raw):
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


def _store_points(kind, result):
    fetched = time.time()
    _write_point_snapshot(kind, result, fetched)
    POINTS[kind] = (time.monotonic() + source.TTL, result)
    FETCHED_AT[kind] = fetched
    _RETRY_AFTER.pop(kind, None)
    _POINT_INDEXES.pop(kind, None)
    return result


def _fetch_points(kind, layer):
    """Page through the whole layer within the deadline and publish the points."""
    points, seen = [], set()
    deadline = time.monotonic() + 20
    for offset in range(0, _MAX_POINTS, 3000):
        if time.monotonic() > deadline:
            raise ValueError("Overview source deadline exceeded")
        raw = json.loads(
            source.download(f"{source.BASE}/{layer}/query?{urlencode(_page_params(kind, offset))}")
        )
        features = _page_features(raw)
        points.extend(_page_points(kind, features, seen))
        if not raw.get("exceededTransferLimit"):
            return _store_points(kind, tuple(points))
        if not features:
            raise ValueError("Incomplete overview response")
    raise ValueError("Overview source exceeds feature budget")


_COLOURS = {
    "protectedAreas": (38, 113, 67, 210),
    "natureMonuments": (70, 120, 43, 220),
    "notableTrees": (34, 121, 76, 210),
}


def _points_by_longitude(kind):
    """(points sorted west to east, their longitudes), re-sorted only when the set changes."""
    points = overview_points(kind)
    index = _POINT_INDEXES.get(kind)
    if index is None or index[0] is not points:
        ordered = tuple(sorted(points))
        index = (points, ordered, tuple(point[0] for point in ordered))
        _POINT_INDEXES[kind] = index
    return index[1], index[2]


def _marker_pixels(kind, bounds):
    """Distinct pixel positions of the points in and just around a tile."""
    west, _south, east, north = bounds
    width = east - west
    points, longitudes = _points_by_longitude(kind)
    # Binary-search the tile's longitude strip instead of scanning 27k trees
    # for every tile on every zoom. Include a symbol-sized tile-edge buffer.
    pad = width * 4 / 256
    strip = points[bisect_left(longitudes, west - pad) : bisect_right(longitudes, east + pad)]
    # Rasterise each pixel location only once, keeping dense national views cheap.
    pixels = set()
    for x, y in strip:
        px, py = round((x - west) / width * 256), round((north - y) / width * 256)
        if -4 <= px <= 260 and -4 <= py <= 260:
            pixels.add((px, py))
    return pixels


def overview_tile(kind, bounds):
    image = Image.new("RGBA", (256, 256))
    draw = ImageDraw.Draw(image)
    colour = _COLOURS[kind]
    if bounds[2] - bounds[0] < 20000:
        radius, fill, outline = 3, colour, (255, 255, 255, 210)
    else:
        radius, fill, outline = 1, (*colour[:3], 135), None
    for px, py in _marker_pixels(kind, bounds):
        draw.ellipse(
            (px - radius, py - radius, px + radius, py + radius), fill=fill, outline=outline
        )
    out = BytesIO()
    image.save(out, "PNG")
    return out.getvalue()
