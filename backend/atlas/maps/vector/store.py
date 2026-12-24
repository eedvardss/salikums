"""Shared exact-source geometry store and native vector tiles; isolated from company DB."""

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
from functools import partial
from pathlib import Path

import mapbox_vector_tile
from fastapi import HTTPException, Response
from shapely import from_wkb, make_valid, to_wkb
from shapely.errors import GEOSException
from shapely.geometry import box

from ..cache import READ_ONLY, ByteLRU, staging_file, write_atomic
from ..tiles import WORLD, checked_tile_bounds

EXTENT = 8192
# native-3: z<11 point cells use floor, so west/south buffer points no longer share cell 0.
RENDER_VERSION = "native-3"
DEFAULT_BOUNDS = [20.8, 55.5, 28.4, 58.2]
# Fast prepared-file reads never wait behind per-source geometry encoding.
_READ_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="vector-cache-read")
# feature_kind is not created for new snapshots: UNIQUE(kind,source_id) already
# indexes every kind lookup. Older snapshots keep their (harmless) extra index.
SCHEMA = """
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE layers(kind TEXT PRIMARY KEY,metadata TEXT NOT NULL);
CREATE TABLE features(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,source_id TEXT NOT NULL,
 geometry BLOB NOT NULL,overview BLOB NOT NULL,area REAL NOT NULL,properties TEXT NOT NULL,
 UNIQUE(kind,source_id));
CREATE VIRTUAL TABLE spatial USING rtree(id,minx,maxx,miny,maxy);
CREATE INDEX feature_area ON features(area);
"""
# Every source geometry must lie in this generous EPSG:3857 Latvia envelope.
_IMPORT_ENVELOPE = (1900000, 7000000, 3500000, 8500000)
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


def geographic_bounds(extent):
    """Outward-rounded geographic coverage, including a one-metre safety margin."""
    if not extent or any(value is None or not math.isfinite(value) for value in extent):
        return None
    west, south, east, north = extent

    def longitude(x):
        return x / WORLD * 180

    def latitude(y):
        return math.degrees(math.atan(math.sinh(y / WORLD * math.pi)))

    return [
        math.floor(longitude(west - 1) * 1e6) / 1e6,
        math.floor(latitude(south - 1) * 1e6) / 1e6,
        math.ceil(longitude(east + 1) * 1e6) / 1e6,
        math.ceil(latitude(north + 1) * 1e6) / 1e6,
    ]


def backfill_geographic_bounds(path):
    """Explicit offline metadata migration; never scans the RTree on requests."""
    with sqlite3.connect(f"file:{Path(path)}?mode=rw", uri=True) as db:
        db.execute("BEGIN IMMEDIATE")
        metadata = dict(db.execute("SELECT key,value FROM metadata"))
        if metadata.get("complete") != "true":
            raise ValueError("Complete vector snapshot required")
        extent = db.execute(
            "SELECT min(minx),min(miny),max(maxx),max(maxy) FROM spatial"
        ).fetchone()
        bounds = geographic_bounds(extent)
        if bounds is None:
            raise ValueError("Snapshot has no spatial coverage")
        db.execute(
            "INSERT OR REPLACE INTO metadata VALUES(?,?)", ("geographic_bounds", json.dumps(bounds))
        )
    return bounds


def _valid_property(key, value):
    if not isinstance(key, str) or len(key) > 64:
        return False
    if not isinstance(value, (str, int, float, bool, type(None))):
        return False
    if isinstance(value, str):
        return len(value) <= 500
    return not isinstance(value, float) or math.isfinite(value)


def _validated_geometry(geom):
    """Repair invalid source geometry; return (geometry, repaired) or raise."""
    if geom is None or geom.is_empty:
        raise ValueError("Missing source geometry")
    repaired = not geom.is_valid
    if repaired:
        geom = make_valid(geom)
    if geom.is_empty:
        raise ValueError("Unusable repaired geometry")
    west, south, east, north = geom.bounds
    minx, miny, maxx, maxy = _IMPORT_ENVELOPE
    if not all(math.isfinite(v) for v in geom.bounds) or not (
        minx <= west <= east <= maxx and miny <= south <= north <= maxy
    ):
        raise ValueError("Source geometry outside Latvia import envelope")
    return geom, repaired


def publish_snapshot(path, layer_metadata, features):
    """Stream EPSG3857 Shapely features into a new DB; publish only after success.

    Each item is {kind,source_id,geometry,properties:{}}. Kind metadata must describe
    only fully fetched sources; partial/failed sources are not published. Generator
    exceptions and duplicate source identifiers leave the previous DB untouched.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    _check_layer_metadata(layer_metadata)
    stage = staging_file(path.parent, path.stem + "-stage-")
    db = sqlite3.connect(stage)
    digest = hashlib.sha256()
    try:
        db.execute("PRAGMA journal_mode=OFF")
        db.executescript(SCHEMA)
        counts, repairs, extent = _write_features(db, layer_metadata, features, digest)
        for kind, meta in layer_metadata.items():
            full = {
                **meta,
                "id": kind,
                "sourceLayer": kind,
                "complete": True,
                "featureCount": counts[kind],
                "repairedGeometries": repairs[kind],
            }
            db.execute(
                "INSERT INTO layers VALUES(?,?)", (kind, json.dumps(full, separators=(",", ":")))
            )
        snapshot = digest.hexdigest()[:24]
        db.executemany(
            "INSERT INTO metadata VALUES(?,?)", [("complete", "true"), ("generation", snapshot)]
        )
        if extent is not None:
            db.execute(
                "INSERT INTO metadata VALUES(?,?)",
                ("geographic_bounds", json.dumps(geographic_bounds(extent))),
            )
        db.commit()
        db.execute("PRAGMA optimize")
        db.close()
        stage.replace(path)
        return {"generation": snapshot, "counts": counts, "repairedGeometries": repairs}
    except BaseException:  # Ctrl-C too: never leave the stage file behind
        db.close()
        stage.unlink(missing_ok=True)
        raise


def _check_layer_metadata(layer_metadata):
    if not layer_metadata or any(
        not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", kind) for kind in layer_metadata
    ):
        raise ValueError("Invalid vector layer names")
    if any(meta.get("complete") is False for meta in layer_metadata.values()):
        raise ValueError("Cannot publish an incomplete layer")


def _write_features(db, layer_metadata, features, digest):
    """Insert every feature; return per-kind counts and repairs and the overall extent."""
    counts = dict.fromkeys(layer_metadata, 0)
    repairs = dict.fromkeys(layer_metadata, 0)
    extent = None
    for item in features:
        kind, repaired, bounds = _write_feature(db, item, layer_metadata, digest)
        repairs[kind] += repaired
        extent = _widened(extent, bounds)
        counts[kind] += 1
        if sum(counts.values()) % 5000 == 0:
            db.commit()
    return counts, repairs, extent


def _widened(extent, bounds):
    if extent is None:
        return bounds
    return (
        min(extent[0], bounds[0]),
        min(extent[1], bounds[1]),
        max(extent[2], bounds[2]),
        max(extent[3], bounds[3]),
    )


def _source_identity(item):
    source_id = str(item["source_id"])
    if not source_id or len(source_id) > 160:
        raise ValueError("Invalid source identity")
    return source_id


def _encoded_properties(item):
    """Validated tile properties without nulls, as compact sorted JSON."""
    props = item.get("properties") or {}
    if not isinstance(props, dict) or len(props) > 24:
        raise ValueError("Too many tile properties")
    if not all(_valid_property(key, value) for key, value in props.items()):
        raise ValueError("Invalid tile property")
    props = {k: v for k, v in props.items() if v is not None}
    return json.dumps(props, separators=(",", ":"), sort_keys=True)


def _visibility_area(item):
    """Optional non-negative finite area that ranks a part as visibly as its parent."""
    visibility = item.get("visibility_area")
    if visibility is not None and (
        type(visibility) not in (int, float) or not math.isfinite(visibility) or visibility < 0
    ):
        raise ValueError("Invalid parent visibility area")
    return visibility


def _write_feature(db, item, layer_metadata, digest):
    """Validate and insert one feature and fold it into ``digest``; return (kind, repaired, bounds)."""
    kind = item["kind"]
    if kind not in layer_metadata:
        raise ValueError("Unlisted source layer")
    source_id = _source_identity(item)
    geom, repaired = _validated_geometry(item["geometry"])
    bounds = geom.bounds
    encoded = _encoded_properties(item)
    visibility = _visibility_area(item)
    priority = max(geom.area, visibility) if visibility is not None else geom.area
    raw = to_wkb(geom)
    # This copy is only a national-scale drawing aid. Exact source WKB is
    # always retained and used at detail scales and for object lookup.
    overview = to_wkb(geom.simplify(60, preserve_topology=True))
    cursor = db.execute(
        "INSERT INTO features(kind,source_id,geometry,overview,area,properties) VALUES(?,?,?,?,?,?)",
        (kind, source_id, raw, overview, priority, encoded),
    )
    db.execute(
        "INSERT INTO spatial VALUES(?,?,?,?,?)",
        (cursor.lastrowid, bounds[0], bounds[2], bounds[1], bounds[3]),
    )
    digest.update(kind.encode() + b"\0" + source_id.encode() + b"\0" + raw + encoded.encode())
    if visibility is not None:
        digest.update(b"visibility-area:" + repr(priority).encode())
    return kind, repaired, bounds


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


class TileDelivery:
    """Coalesced, bounded tile production: a cache lookup, then an encoder.

    Lookups run in a small shared read pool, so prepared tiles never wait behind
    CPU-bound encoding. Concurrent requests for one tile share a future; at most
    MAX_FLIGHTS tiles and MAX_ENCODING encodings are admitted before 503.
    """

    MAX_FLIGHTS = 4096
    MAX_ENCODING = 1024

    def __init__(self, pool, cache):
        self.pool = pool
        self.cache = cache
        self.lock = threading.Lock()
        self.flights = {}
        self.encoding = 0

    def remembered(self, key):
        return self.cache.get(key)

    def deliver(self, key, lookup, generate):
        """Future of tile bytes: ``lookup()`` may return None, then ``generate()`` runs."""
        with self.lock:
            if key in self.flights:
                return self.flights[key]
            if len(self.flights) >= self.MAX_FLIGHTS:
                raise HTTPException(503, "Karte ir noslogota.")
            future = Future()
            self.flights[key] = future
        future.add_done_callback(partial(self._flight_completed, key))
        try:
            _READ_POOL.submit(lookup).add_done_callback(
                partial(self._flight_looked_up, future, generate)
            )
        except Exception as error:  # noqa: BLE001 - the failure is handed to the waiting request
            future.set_exception(error)
        return future

    @staticmethod
    def _settle_flight(future, source):
        """Hand ``source``'s result or failure to ``future`` unless it is already settled."""
        if future.done():
            return
        try:
            future.set_result(source.result())
        except Exception as error:  # noqa: BLE001 - the failure is handed to the waiting request
            future.set_exception(error)

    def _flight_completed(self, key, result):
        """Remember a successful tile and end the flight either way."""
        try:
            self.cache.put(key, result.result())
        except Exception:  # noqa: BLE001,S110 - the waiting request already holds this failure
            pass  # The awaited future retains the failure for its callers.
        finally:
            with self.lock:
                self.flights.pop(key, None)

    def _flight_encoded(self, future, result):
        with self.lock:
            self.encoding -= 1
        self._settle_flight(future, result)

    def _flight_looked_up(self, future, generate, result):
        """Settle from the cache lookup, or start encoding when it found nothing."""
        try:
            if result.result() is not None:
                self._settle_flight(future, result)
                return
            self._start_encoding(future, generate)
        except Exception as error:  # noqa: BLE001 - the failure is handed to the waiting request
            if not future.done():
                future.set_exception(error)

    def _start_encoding(self, future, generate):
        """Admit one encoding (503 past MAX_ENCODING) and settle ``future`` when it ends."""
        with self.lock:
            if self.encoding >= self.MAX_ENCODING:
                raise HTTPException(503, "Karte ir noslogota.")
            self.encoding += 1
        try:
            generated = self.pool.submit(generate)
        except Exception:
            with self.lock:
                self.encoding -= 1
            raise
        generated.add_done_callback(partial(self._flight_encoded, future))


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
            geometry = from_wkb(raw)
            try:
                geometry = geometry.intersection(clip)
            except GEOSException:
                geometry = make_valid(geometry).intersection(clip)
            for part in geometry_parts(geometry):
                if z < 14 and part.geom_type not in ("Point", "MultiPoint"):
                    part = part.simplify(span / 256 * 0.12, preserve_topology=True)
                if part.is_empty:
                    continue
                if z < 11 and part.geom_type == "Point":
                    # floor, not int(): buffer points west/south of the tile get
                    # negative cells instead of colliding with the tile's own cell 0.
                    cell = (
                        math.floor((part.x - bounds[0]) / (span / 512)),
                        math.floor((part.y - bounds[1]) / (span / 512)),
                    )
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
