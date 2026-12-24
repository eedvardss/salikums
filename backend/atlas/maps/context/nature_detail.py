"""Detailed DAP exports: 512-pixel metatiles of 2x2 map tiles, cached in memory and SQLite.

A metatile is identified by its even north-west (x, y). Stale copies are served at once
and refreshed in the background.
"""

import math
import sqlite3
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
from io import BytesIO
from urllib.parse import urlencode

from fastapi import HTTPException
from PIL import Image

from ..cache import READ_ONLY, ByteLRU
from ..tiles import block_bounds
from . import nature_source as source

_CACHE = ByteLRU(256, 16 * 1024 * 1024, size=lambda item: len(item[1]))
_FLIGHTS = {}
_RETRY_AFTER = {}
_LOCK = threading.Lock()
_DISK_BYTES = 96 * 1024 * 1024
_DISK_ROWS = 2048
_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="nature-detail")


def _tile_key(kind, z, x, y):
    return f"{kind}:{z}:{x}:{y}:native-v1"


def _read_disk(key):
    path = source.SNAPSHOT_DIR / "detail-native-v1.sqlite"
    if not path.exists():
        return None
    try:
        with READ_ONLY.connect(path, timeout=0.25) as db:
            row = db.execute("SELECT fetched,png FROM tiles WHERE key=?", (key,)).fetchone()
        if (
            row
            and math.isfinite(row[0])
            and 0 <= row[0] <= time.time()
            and len(row[1]) <= source.MAX_BYTES
        ):
            with Image.open(BytesIO(row[1])) as image:
                if image.format != "PNG" or image.size != (512, 512):
                    return None
                image.verify()
            return row[0], row[1]
    except (OSError, ValueError, sqlite3.Error):
        pass
    return None


def _evict_oldest(db, count, size):
    if count <= _DISK_ROWS and size <= _DISK_BYTES:
        return
    for key, byte_count in db.execute(
        "SELECT key,length(png) FROM tiles ORDER BY fetched"
    ).fetchall():
        if count <= _DISK_ROWS and size <= _DISK_BYTES:
            break
        db.execute("DELETE FROM tiles WHERE key=?", (key,))
        count -= 1
        size -= byte_count


def _write_disk(key, fetched, data):
    try:
        source.SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        with closing(
            sqlite3.connect(source.SNAPSHOT_DIR / "detail-native-v1.sqlite", timeout=1)
        ) as db:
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
            _evict_oldest(db, count, size)
            db.commit()
    except (OSError, sqlite3.Error):
        # Cache permissions/full disks do not invalidate a successful provider image.
        pass


def _download_metatile(kind, z, x, y):
    layer, _ = source.source_layer(kind)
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
    data = source.download(f"{source.BASE}/export?{urlencode(params)}")
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.size != (512, 512):
            raise ValueError("Invalid native detail image")
        image.verify()
    return data


def _run_load(kind, z, x, y, key, future):
    try:
        data = _download_metatile(kind, z, x, y)
        item = (time.time(), data)
        _write_disk(key, *item)
        _CACHE.put(key, item)
        with _LOCK:
            _RETRY_AFTER.pop(key, None)
        future.set_result(item)
    except Exception as exc:  # noqa: BLE001 - the failure is handed to the waiting request
        with _LOCK:
            _RETRY_AFTER[key] = time.monotonic() + 60
            while len(_RETRY_AFTER) > 512:
                _RETRY_AFTER.pop(next(iter(_RETRY_AFTER)))
        future.set_exception(exc)
    finally:
        with _LOCK:
            _FLIGHTS.pop(key, None)


def begin_load(kind, z, x, y, *, refresh=False):
    """Start or join the export of one metatile; a background ``refresh`` gives up quietly."""
    key = _tile_key(kind, z, x, y)
    with _LOCK:
        future = _FLIGHTS.get(key)
        if future is not None:
            return future
        cached = _CACHE.get(key)
        if cached and time.time() - cached[0] < source.TTL:
            future = Future()
            future.set_result(cached)
            return future
        if _RETRY_AFTER.get(key, 0) > time.monotonic():
            if refresh:
                return None
            raise HTTPException(502, "DAP kartes avots pašlaik nav pieejams")
        if len(_FLIGHTS) >= 64:
            if refresh:
                return None
            raise HTTPException(503, "Dabas datu avots ir aizņemts; mēģiniet vēlreiz")
        future = _FLIGHTS[key] = Future()
    _POOL.submit(_run_load, kind, z, x, y, key, future)
    return future


def stored_metatile(kind, z, x, y):
    key = _tile_key(kind, z, x, y)
    item = _CACHE.get(key)
    if item is None:
        item = _read_disk(key)
        if item:
            _CACHE.put(key, item)
    if item and time.time() - item[0] >= source.TTL:
        begin_load(kind, z, x, y, refresh=True)
    return item


def metatile(kind, z, x, y):
    item = stored_metatile(kind, z, x, y)
    return item if item else begin_load(kind, z, x, y).result(timeout=30)


def crop(data, dx, dy):
    with Image.open(BytesIO(data)) as image:
        cropped = image.crop((dx * 256, dy * 256, (dx + 1) * 256, (dy + 1) * 256))
        out = BytesIO()
        cropped.save(out, "PNG")
    return out.getvalue()
