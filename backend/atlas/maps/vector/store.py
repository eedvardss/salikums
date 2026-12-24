"""Native vector tiles served from an exact-geometry SQLite snapshot; isolated from company DB."""

import asyncio
import gzip
import hashlib
import json
import math
import re
import sqlite3
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager, suppress
from pathlib import Path

import mapbox_vector_tile
from fastapi import HTTPException, Response
from shapely import from_wkb, make_valid
from shapely.errors import GEOSException
from shapely.geometry import box

from ..cache import READ_ONLY, ByteLRU, write_atomic
from ..tiles import WORLD, checked_tile_bounds
from .snapshot import publish_snapshot
from .tile_delivery import TileDelivery

# publish_snapshot stays importable from here for georiga/import_layers.py only: that file's
# source text is part of every layer's snapshot token, so editing its import line would
# rebuild all GEO RĪGA layers.
__all__ = [
    "EXTENT",
    "WORLD",
    "VectorStore",
    "gzip_tile",
    "occupied_tiles",
    "prepared_manifest",
    "prepared_router",
    "publish_snapshot",
    "run_preparation",
    "tile_bounds",
    "tile_response",
]

EXTENT = 8192
# native-3: z<11 point cells use floor, so west/south buffer points no longer share cell 0.
RENDER_VERSION = "native-3"
DEFAULT_BOUNDS = [20.8, 55.5, 28.4, 58.2]
# Tiles entirely outside this envelope are empty without any lookup.
_SERVED_ENVELOPE = (2300000, 7400000, 3200000, 8050000)


def tile_bounds(z, x, y, maxzoom=16):
    return checked_tile_bounds(z, x, y, 4, maxzoom)


def geometry_parts(geom):
    if geom.is_empty:
        return []
    if geom.geom_type == "GeometryCollection":
        return [part for item in geom.geoms for part in geometry_parts(item)]
    return [geom]


def _clipped(geometry, clip):
    try:
        return geometry.intersection(clip)
    except GEOSException:
        return make_valid(geometry).intersection(clip)


def _point_cell(point, bounds):
    """The 1/512-tile cell of a point; low zooms draw one point per cell."""
    size = (bounds[2] - bounds[0]) / 512
    # floor, not int(): buffer points west/south of the tile get
    # negative cells instead of colliding with the tile's own cell 0.
    return math.floor((point.x - bounds[0]) / size), math.floor((point.y - bounds[1]) / size)


def gzip_tile(layers, bounds, extent=EXTENT):
    """Deterministic gzip-compressed MVT bytes for {name: features} quantized to bounds."""
    encoded = mapbox_vector_tile.encode(
        [{"name": name, "features": features} for name, features in layers.items()],
        default_options={"quantize_bounds": bounds, "extents": extent},
    )
    return gzip.compress(encoded, compresslevel=3, mtime=0)


def tile_response(data, generation, z, x, y, started):
    return Response(
        data,
        media_type="application/vnd.mapbox-vector-tile",
        headers={
            "Content-Encoding": "gzip",
            "Cache-Control": "public, max-age=86400, immutable",
            "ETag": f'"{generation}-{z}-{x}-{y}"',
            "Server-Timing": f"vector;dur={(time.perf_counter() - started) * 1000:.2f}",
        },
    )


def occupied_tiles(db, minzoom, maxzoom, limit=100000):
    """Tiles touched by any RTree bound (plus a 1/512-tile clip margin)."""
    tiles = set()
    query = """SELECT DISTINCT CAST((minx+?)/? AS INTEGER),CAST((maxx+?)/? AS INTEGER),
        CAST((?-maxy)/? AS INTEGER),CAST((?-miny)/? AS INTEGER) FROM spatial"""
    for z in range(minzoom, maxzoom + 1):
        span = 2 * WORLD / 2**z
        padding = span / 512
        # Group millions of RTree rows into occupied tile ranges in SQLite;
        # never allocate an all-source bounds list in Python.
        parameters = (
            WORLD - padding,
            span,
            WORLD + padding,
            span,
            WORLD - padding,
            span,
            WORLD + padding,
            span,
        )
        last = 2**z - 1
        for firstx, lastx, firsty, lasty in db.execute(query, parameters):
            for x in range(max(0, firstx), min(last, lastx) + 1):
                tiles.update((z, x, y) for y in range(max(0, firsty), min(last, lasty) + 1))
            if len(tiles) > limit:
                raise ValueError(f"Preparation exceeds {limit}-tile limit")
    return sorted(tiles)


class VectorStore(TileDelivery):
    # Generated z11+ tiles persist across restarts and warm-up runs. The old
    # 2048-tile/64 MB bound evicted whatever a user had just looked at.
    DETAIL_MAX_TILES = 800_000
    DETAIL_MAX_BYTES = 6 * 1024**3

    def __init__(self, path, layer_names, tile_prefix, *, maxzoom=16, tight_bounds=False):
        super().__init__(
            ThreadPoolExecutor(max_workers=3, thread_name_prefix="local-vector"),
            ByteLRU(8192, 96 * 1024 * 1024),
        )
        self.path = Path(path)
        self.layer_names = tuple(layer_names)
        self.tile_prefix = tile_prefix.rstrip("/")
        self.maxzoom = maxzoom
        self.tight_bounds = tight_bounds
        self.detail_path = self.path.with_suffix(".tiles.sqlite")
        self.disk_lock = threading.Lock()
        self.disk_ready = False
        self._detail_stats = None
        self._empty = None

    @contextmanager
    def connect(self):
        if not self.path.is_file():
            raise HTTPException(503, "Vektoru dati vēl nav sagatavoti.")
        with READ_ONLY.connect(self.path, timeout=2) as db:
            yield db

    def generation(self, snapshot):
        return hashlib.sha256(f"{snapshot}:{RENDER_VERSION}:{self.maxzoom}".encode()).hexdigest()[
            :16
        ]

    def tile_file(self, generation, z, x, y):
        return (
            self.path.parent
            / (self.path.stem + "-tiles")
            / generation
            / str(z)
            / str(x)
            / f"{y}.mvt.gz"
        )

    def validate_generation(self, db, generation):
        """Start a read snapshot and require it to be the complete ``generation``."""
        db.execute("BEGIN")
        metadata = dict(db.execute("SELECT key,value FROM metadata"))
        if metadata.get("complete") != "true":
            raise HTTPException(503, "Vektoru dati vēl nav sagatavoti.")
        if self.generation(metadata.get("generation", "")) != generation:
            raise HTTPException(404, "Datu versija ir mainījusies.")
        return metadata

    def _manifest_bounds(self, metadata):
        if not self.tight_bounds:
            return DEFAULT_BOUNDS
        try:
            candidate = json.loads(metadata.get("geographic_bounds", "null"))
        except (ValueError, TypeError):
            return DEFAULT_BOUNDS
        if (
            isinstance(candidate, list)
            and len(candidate) == 4
            and all(type(v) in (int, float) and math.isfinite(v) for v in candidate)
            and -180 <= candidate[0] < candidate[2] <= 180
            and -85.1 <= candidate[1] < candidate[3] <= 85.1
        ):
            return candidate
        return DEFAULT_BOUNDS

    def manifest(self):
        if not self.path.is_file():
            return {"available": False, "complete": False, "layers": []}
        with self.connect() as db:
            metadata = dict(db.execute("SELECT key,value FROM metadata"))
            layers = [
                json.loads(row[0])
                for row in db.execute("SELECT metadata FROM layers ORDER BY kind")
            ]
        complete = metadata.get("complete") == "true"
        bounds = self._manifest_bounds(metadata)
        generation = self.generation(metadata.get("generation", ""))
        tiles = [f"{self.tile_prefix}/{generation}/{{z}}/{{x}}/{{y}}.mvt"]
        common = {
            "available": complete,
            "generation": generation,
            "tiles": tiles,
            "minzoom": 4,
            "maxzoom": self.maxzoom,
        }
        return {
            "available": complete,
            "complete": complete,
            "generation": generation,
            "tiles": tiles,
            "minzoom": 4,
            "maxzoom": self.maxzoom,
            "overviewGeneralized": True,
            "bounds": bounds,
            "layers": [{**layer, **common, "bounds": bounds} for layer in layers],
        }

    def _feature_rows(self, db, z, clip_bounds, threshold):
        columns = "SELECT f.id,f.kind,f.source_id,CASE WHEN ? THEN f.overview ELSE f.geometry END,f.properties"
        predicates = "s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=?"
        west, south, east, north = clip_bounds
        params = (z < 10, east, west, north, south)
        if (
            z < 10
            and db.execute("SELECT 1 FROM sqlite_master WHERE name='feature_area'").fetchone()
        ):
            if z >= 8:
                # At regional scales the spatial window is far more selective
                # than the global area range, especially for millions of forests.
                # Preserve area-index order exactly so immutable bytes stay valid.
                base = (
                    columns
                    + " FROM spatial s CROSS JOIN features f ON f.id=s.id WHERE "
                    + predicates
                )
                query = (
                    "SELECT * FROM (" + base + " AND f.area>=? ORDER BY f.area,f.id) UNION ALL "
                    "SELECT * FROM (" + base + " AND f.area=0 ORDER BY f.id)"
                )
            else:
                base = (
                    columns
                    + " FROM features f INDEXED BY feature_area CROSS JOIN spatial s ON s.id=f.id WHERE "
                    + predicates
                )
                query = base + " AND f.area>=? UNION ALL " + base + " AND f.area=0"
            return db.execute(query, (*params, threshold, *params))
        query = (
            columns
            + " FROM spatial s JOIN features f ON f.id=s.id WHERE "
            + predicates
            + " AND (f.area=0 OR f.area>=?)"
        )
        return db.execute(query, (*params, threshold))

    def encode(self, db, z, x, y):
        bounds = tile_bounds(z, x, y, self.maxzoom)
        span = bounds[2] - bounds[0]
        clip = box(*bounds).buffer(span / EXTENT * 16)
        threshold = (span / 256) ** 2 * 0.15 if z < 13 else 0
        layers = {kind: [] for kind in self.layer_names}
        point_cells = {kind: set() for kind in self.layer_names}
        for fid, kind, source_id, raw, props in self._feature_rows(db, z, clip.bounds, threshold):
            if kind not in layers:
                continue
            for part in geometry_parts(_clipped(from_wkb(raw), clip)):
                if z < 14 and part.geom_type not in ("Point", "MultiPoint"):
                    part = part.simplify(span / 256 * 0.12, preserve_topology=True)
                if part.is_empty:
                    continue
                if z < 11 and part.geom_type == "Point":
                    cell = _point_cell(part, bounds)
                    if cell in point_cells[kind]:
                        continue
                    point_cells[kind].add(cell)
                layers[kind].append(
                    {
                        "id": fid,
                        "geometry": part,
                        "properties": {**json.loads(props), "source_id": source_id, "kind": kind},
                    }
                )
        return gzip_tile(layers, bounds)

    @contextmanager
    def detail_cache(self):
        with self.disk_lock:
            db = sqlite3.connect(self.detail_path, timeout=3)
            try:
                # WAL with NORMAL sync: a crash can lose the latest cached tile,
                # never corrupt the cache, and each put avoids a full fsync.
                db.execute("PRAGMA synchronous=NORMAL")
                if not self.disk_ready:
                    db.execute("PRAGMA journal_mode=WAL")
                    db.execute(
                        "CREATE TABLE IF NOT EXISTS tiles(key TEXT PRIMARY KEY,data BLOB NOT NULL,"
                        "touched REAL NOT NULL)"
                    )
                    db.execute("CREATE INDEX IF NOT EXISTS touched ON tiles(touched)")
                    self.disk_ready = True
                yield db
                db.commit()
            finally:
                db.close()

    def _touch(self, key):
        """Refresh LRU age opportunistically; a skipped touch never affects delivery."""
        if not self.disk_lock.acquire(blocking=False):
            return
        try:
            touch = sqlite3.connect(f"file:{self.detail_path}?mode=rw", uri=True, timeout=0)
            try:
                touch.execute("UPDATE tiles SET touched=? WHERE key=?", (time.time(), key))
                touch.commit()
            finally:
                touch.close()
        except (OSError, sqlite3.Error):
            pass
        finally:
            self.disk_lock.release()

    def detail_get(self, key):
        if not self.detail_path.is_file():
            return None
        try:
            # WAL readers need neither the writer mutex nor a write transaction.
            # A busy detail writer must not occupy all shared cache-read threads.
            with READ_ONLY.connect(self.detail_path, timeout=0) as db:
                row = db.execute("SELECT data,touched FROM tiles WHERE key=?", (key,)).fetchone()
        except (OSError, sqlite3.Error):
            return None
        if row is None:
            return None
        if time.time() - row[1] > 60:
            self._touch(key)
        return row[0]

    def detail_put(self, key, data):
        try:
            with self.detail_cache() as db:
                old = db.execute("SELECT length(data) FROM tiles WHERE key=?", (key,)).fetchone()
                db.execute("INSERT OR REPLACE INTO tiles VALUES(?,?,?)", (key, data, time.time()))
                if self._detail_stats is None:
                    count, size = db.execute(
                        "SELECT count(*),coalesce(sum(length(data)),0) FROM tiles"
                    ).fetchone()
                else:
                    count = self._detail_stats[0] + (0 if old else 1)
                    size = self._detail_stats[1] + len(data) - (old[0] if old else 0)
                if count > self.DETAIL_MAX_TILES or size > self.DETAIL_MAX_BYTES:
                    # Drop the least recently used 2 % in one pass.
                    evicted = db.execute(
                        "SELECT key,length(data) FROM tiles ORDER BY touched LIMIT ?",
                        (max(1, count // 50),),
                    ).fetchall()
                    db.executemany("DELETE FROM tiles WHERE key=?", [(row[0],) for row in evicted])
                    count -= len(evicted)
                    size -= sum(row[1] for row in evicted)
                self._detail_stats = (count, size)
        except (OSError, sqlite3.Error):
            pass

    def _cached(self, generation, z, x, y):
        """Generation-validated memory/disk lookup, restricted to the small I/O pool."""
        with self.connect() as db:
            self.validate_generation(db, generation)
            data = self.remembered((generation, z, x, y))
            if data is not None:
                return data
            disk = self.tile_file(generation, z, x, y)
            if disk.is_file():
                return disk.read_bytes()
            return self.detail_get(f"{generation}/{z}/{x}/{y}") if z > 10 else None

    def _generate(self, generation, z, x, y):
        disk = self.tile_file(generation, z, x, y)
        with self.connect() as db:
            self.validate_generation(db, generation)
            if disk.is_file():
                return disk.read_bytes()
            key = f"{generation}/{z}/{x}/{y}"
            if z > 10:
                cached = self.detail_get(key)
                if cached is not None:
                    return cached
            data = self.encode(db, z, x, y)
        # National overview files are finite; arbitrary detail persists in a
        # bounded LRU SQLite cache so process restarts keep visited places.
        if z <= 10:
            with suppress(OSError):
                write_atomic(disk, data)
        else:
            self.detail_put(key, data)
        return data

    def persist_prepared(self, generation, z, x, y):
        """Encode one tile straight to its durable file; returns its size in bytes."""
        destination = self.tile_file(generation, z, x, y)
        with self.connect() as db:
            db.execute("BEGIN")
            metadata = dict(db.execute("SELECT key,value FROM metadata"))
            if (
                metadata.get("complete") != "true"
                or self.generation(metadata.get("generation", "")) != generation
            ):
                raise ValueError("Source snapshot changed during tile preparation")
            if destination.is_file():
                return destination.stat().st_size
            data = self.encode(db, z, x, y)
        try:
            write_atomic(destination, data)
            persisted = destination.stat().st_size == len(data)
        except OSError as error:
            raise OSError(f"Prepared vector tile was not persisted: {destination}") from error
        if not persisted:
            raise OSError(f"Prepared vector tile was not persisted: {destination}")
        return len(data)

    def empty_tile(self):
        if self._empty is None:
            layers = [{"name": kind, "features": []} for kind in self.layer_names]
            self._empty = gzip.compress(mapbox_vector_tile.encode(layers), mtime=0)
        return self._empty

    def _future(self, generation, z, x, y):
        west, south, east, north = tile_bounds(z, x, y, self.maxzoom)
        if not re.fullmatch(r"[a-f0-9]{16}", generation):
            raise HTTPException(404, "Nezināma datu versija.")
        minx, miny, maxx, maxy = _SERVED_ENVELOPE
        if east < minx or west > maxx or north < miny or south > maxy:
            result = Future()
            result.set_result(self.empty_tile())
            return result
        return self.deliver(
            (generation, z, x, y),
            lambda: self._cached(generation, z, x, y),
            lambda: self._generate(generation, z, x, y),
        )

    def tile(self, generation, z, x, y):
        return self._future(generation, z, x, y).result(timeout=90)

    async def tile_response(self, generation, z, x, y):
        started = time.perf_counter()
        future = self._future(generation, z, x, y)
        data = await asyncio.wait_for(asyncio.shield(asyncio.wrap_future(future)), 90)
        return tile_response(data, generation, z, x, y, started)


def prepared_manifest(store):
    """Store manifest, available only once its overview pyramid was prepared."""
    manifest = store.manifest()
    try:
        ready = json.loads(store.path.with_suffix(".ready.json").read_text())
        prepared = ready.get("complete") is True and ready.get("generation") == manifest.get(
            "generation"
        )
    except (OSError, ValueError):
        prepared = False
    return {
        **manifest,
        "available": bool(manifest.get("complete") and prepared),
        "overviewPrepared": prepared,
        "layers": [
            {**layer, "available": bool(layer.get("complete") and prepared)}
            for layer in manifest.get("layers", [])
        ],
    }


def run_preparation(executor, function, tasks, workers, every, progress):
    """Map picklable tile jobs over ``executor`` and print JSON progress; returns their sum."""
    total = 0
    with executor(max_workers=workers) as pool:
        for count, size in enumerate(pool.map(function, tasks), 1):
            total += size
            if count % every == 0 or count == len(tasks):
                print(json.dumps(progress(count, total)), flush=True)
    return total


def prepared_router(prefix, store, **options):
    """Routes serving one store's prepared manifest and its immutable tiles."""
    from fastapi import APIRouter

    router = APIRouter(prefix=prefix, **options)

    @router.get("/manifest")
    def manifest():
        return prepared_manifest(store)

    @router.get("/{generation}/{z}/{x}/{y}.mvt")
    async def tile(generation: str, z: int, x: int, y: int):
        return await store.tile_response(generation, z, x, y)

    return router
