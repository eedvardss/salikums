"""Protected-area boundaries at zoom 8, prepared nationally from one exact DAP export."""

import hashlib
import json
import math
import os
import re
import shutil
import tempfile
import threading
import time
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode

from PIL import Image

from ..cache import write_atomic
from ..tiles import block_bounds, tile_range
from . import nature_source as source

_SNAPSHOTS = {}
_REFRESHING = set()
_RETRY_AFTER = {}
_LOCK = threading.Lock()


def _identifies(meta, kind, z):
    return (
        meta.get("source") == source.BASE + "/export"
        and meta.get("kind") == kind
        and meta.get("z") == z
        and bool(re.fullmatch(r"[a-f0-9]{16}", meta.get("generation", "")))
    )


def _fetch_time_ok(meta):
    return (
        isinstance(meta.get("fetched_at"), (int, float))
        and math.isfinite(meta["fetched_at"])
        and 0 <= meta["fetched_at"] <= time.time()
    )


def _extent_ok(meta, z):
    """Integer tile bounds inside zoom ``z``, spanning fewer than 12 tiles each way."""
    for name in ("minX", "maxX", "minY", "maxY"):
        if (
            isinstance(meta.get(name), bool)
            or not isinstance(meta.get(name), int)
            or not 0 <= meta[name] < 2**z
        ):
            return False
    return 0 <= meta["maxX"] - meta["minX"] < 12 and 0 <= meta["maxY"] - meta["minY"] < 12


def raster_snapshot(kind, z):
    key = (kind, z)
    if key in _SNAPSHOTS:
        return _SNAPSHOTS[key]
    if key != ("protectedAreas", 8):
        return None
    try:
        path = source.SNAPSHOT_DIR / "protectedAreas-z8-v1.json"
        if path.stat().st_size > 4096:
            return None
        meta = json.loads(path.read_bytes())
        if not (_identifies(meta, kind, z) and _fetch_time_ok(meta) and _extent_ok(meta, z)):
            return None
        _SNAPSHOTS[key] = meta
        return meta
    except (OSError, ValueError, KeyError, TypeError):
        return None


def warm_protected_raster(force=False):
    """The protected-area raster metadata, re-prepared when missing, stale or forced."""
    existing = raster_snapshot("protectedAreas", 8)
    if existing and not force and time.time() - existing["fetched_at"] < source.TTL:
        return existing
    return prepare_protected_raster()


def _tile_directory(generation):
    return source.SNAPSHOT_DIR / f"protectedAreas-z8-{generation}"


def _save_tiles(atlas, xs, ys, destination):
    """Cut the national image into tiles; the directory appears only when complete."""
    source.SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="raster-stage-", dir=source.SNAPSHOT_DIR))
    try:
        for x in xs:
            for y in ys:
                left, top = (x - xs.start) * 256, (y - ys.start) * 256
                atlas.crop((left, top, left + 256, top + 256)).save(stage / f"{x}-{y}.png", "PNG")
        if not destination.exists():
            os.replace(stage, destination)
    finally:
        if stage.exists():
            shutil.rmtree(stage)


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
    raw = source.download(f"{source.BASE}/export?{urlencode(params)}")
    generation = hashlib.sha256(raw).hexdigest()[:16]
    with Image.open(BytesIO(raw)) as image:
        if image.format != "PNG" or image.size != (width, height):
            raise ValueError("Invalid national protected-area export")
        atlas = image.convert("RGBA")
    _save_tiles(atlas, xs, ys, _tile_directory(generation))
    meta = {
        "source": source.BASE + "/export",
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
        source.SNAPSHOT_DIR / "protectedAreas-z8-v1.json", json.dumps(meta, separators=(",", ":"))
    )
    _SNAPSHOTS[("protectedAreas", 8)] = meta
    return meta


def schedule_refresh():
    key = ("protectedAreas", 8)
    with _LOCK:
        if key in _REFRESHING or _RETRY_AFTER.get(key, 0) > time.monotonic():
            return
        _REFRESHING.add(key)

    def refresh():
        try:
            prepare_protected_raster()
        except Exception:  # noqa: BLE001 - a failed refresh keeps the last good data
            _RETRY_AFTER[key] = time.monotonic() + 60
        finally:
            with _LOCK:
                _REFRESHING.discard(key)

    threading.Thread(target=refresh, name="nature-raster-refresh", daemon=True).start()


def raster_tile(kind, z, x, y):
    meta = raster_snapshot(kind, z)
    if not meta or not (meta["minX"] <= x <= meta["maxX"] and meta["minY"] <= y <= meta["maxY"]):
        return None
    path = _tile_directory(meta["generation"]) / f"{x}-{y}.png"
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if time.time() - meta["fetched_at"] >= source.TTL:
        schedule_refresh()
    return data
