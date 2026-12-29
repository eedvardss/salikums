"""Durable, atomically published spatial snapshots of the six public point layers.

Only normalized map features are retained. No owner/person fields are imported.
The serving path never downloads records or deserializes a national collection.
"""

import json
import logging
import math
import os
import sqlite3
import threading
import time
import uuid
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime

from ...core.paths import RUNTIME
from ..cache import READ_ONLY, ByteLRU
from ..tiles import LATVIA_LNGLAT

ROOT = RUNTIME / "map-property-index"
KINDS = frozenset(
    (
        "newBuildings",
        "reconstruction",
        "demolition",
        "apartmentTransactions",
        "landTransactions",
        "houseTransactions",
    )
)
MAX_ROWS = 2_000_000
MAX_BYTES = 800 * 1024 * 1024
TTL = 24 * 3600
_LOCKS = {kind: threading.Lock() for kind in KINDS}
_RETRIES = {}
_READ_CACHE = ByteLRU(32, size=lambda _: 0)
_COUNTRY = LATVIA_LNGLAT
_SCHEMA = """CREATE TABLE features (id INTEGER PRIMARY KEY, payload TEXT NOT NULL, date TEXT NOT NULL,
        lng REAL NOT NULL, lat REAL NOT NULL);
    CREATE VIRTUAL TABLE locations USING rtree(id, west, east, south, north);
    CREATE TABLE metadata (value TEXT NOT NULL);
    CREATE TABLE overview (dx REAL, dy REAL, x INTEGER, y INTEGER, count INTEGER, PRIMARY KEY(dx, dy, x, y));"""
# Exact coordinate predicates correct the RTree's float32 rounding.
_WITHIN = "l.east>=? AND l.west<=? AND l.north>=? AND l.south<=? AND f.lng BETWEEN ? AND ? AND f.lat BETWEEN ? AND ?"


def snapshot_path(kind):
    if kind not in KINDS:
        raise ValueError("Unsupported snapshot kind")
    return ROOT / (kind + ".sqlite")


def _names(db):
    """Tables and indexes present; older snapshots predate several of them."""
    return {row[0] for row in db.execute("SELECT name FROM sqlite_master")}


def publish(kind, pages, source):
    """A process-wide file lock also prevents duplicate multi-worker imports."""
    import fcntl

    path = snapshot_path(kind)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return None
        try:
            return _publish(kind, pages, source)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def _page_rows(features, count, size):
    """Validated (feature, location) rows of one source page and the new totals."""
    rows, locations = [], []
    for feature in features:
        lng, lat = feature["geometry"]["coordinates"]
        if not (
            math.isfinite(lng)
            and math.isfinite(lat)
            and 20.9 <= lng <= 28.3
            and 55.6 <= lat <= 58.15
        ):
            raise ValueError("Invalid source geometry")
        payload = json.dumps(feature, ensure_ascii=False, allow_nan=False)
        count += 1
        size += len(payload.encode())
        if count > MAX_ROWS or size > MAX_BYTES:
            raise ValueError("Spatial snapshot exceeds resource budget")
        rows.append((count, payload, feature["properties"].get("transactionDate", ""), lng, lat))
        locations.append((count, lng, lng, lat, lat))
    return rows, locations, count, size


def _publish(kind, pages, source):
    """Publish only after every bounded source page has successfully completed."""
    path = snapshot_path(kind)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix("." + uuid.uuid4().hex + ".tmp")
    count = size = 0
    started = datetime.now(UTC).isoformat()
    try:
        with closing(sqlite3.connect(temp)) as db:
            # A failed build deletes this private file, so it needs no rollback journal.
            db.execute("PRAGMA journal_mode=OFF")
            db.executescript(_SCHEMA)
            for features in pages:
                rows, locations, count, size = _page_rows(features, count, size)
                db.executemany("INSERT INTO features VALUES (?, ?, ?, ?, ?)", rows)
                db.executemany("INSERT INTO locations VALUES (?, ?, ?, ?, ?)", locations)
                db.commit()
            metadata = dict(
                source,
                fetchedAt=started,
                indexedAt=datetime.now(UTC).isoformat(),
                delivery="local-spatial-index",
            )
            db.execute("INSERT INTO metadata VALUES (?)", (json.dumps(metadata),))
            db.execute(
                "CREATE UNIQUE INDEX feature_source_identity ON features(json_extract(payload, '$.id'))"
            )
            db.execute("CREATE INDEX feature_date ON features(date)")
            db.execute("CREATE INDEX feature_map_sort ON features(id,lng,lat,date)")
            _prepare_country(db)
            _prepare_cells(db)
            for dx, dy in ((0.25, 0.15), (0.1, 0.06)):
                db.execute(
                    "INSERT INTO overview SELECT ?, ?, CAST(lng / ? AS INT), CAST(lat / ? AS INT), "
                    "count(DISTINCT json_extract(payload, '$.id')) FROM features GROUP BY 3, 4",
                    (dx, dy, dx, dy),
                )
            db.commit()
        os.replace(temp, path)
        return count
    finally:
        temp.unlink(missing_ok=True)


@contextmanager
def _reader(path):
    with READ_ONLY.connect(path, timeout=2) as db:
        try:
            yield db
        finally:
            db.set_progress_handler(None, 0)


def read(kind, bounds, limit, grid=None):
    path = snapshot_path(kind)
    if not path.exists():
        return None
    with _reader(path) as db:
        metadata = json.loads(db.execute("SELECT value FROM metadata").fetchone()[0])
        if grid is not None:
            dx, dy = grid
            try:
                rows = db.execute(
                    "SELECT x, y, count FROM overview WHERE dx=? AND dy=? ORDER BY x, y", (dx, dy)
                ).fetchall()
            except sqlite3.OperationalError:
                # Existing snapshots from the first version remain readable.
                rows = db.execute(
                    "SELECT CAST(lng / ? AS INT), CAST(lat / ? AS INT), "
                    "count(DISTINCT json_extract(payload, '$.id')) FROM features "
                    "GROUP BY 1, 2 ORDER BY 1, 2",
                    (dx, dy),
                ).fetchall()
            return [{"x": x, "y": y, "count": count} for x, y, count in rows], metadata
        west, south, east, north = bounds
        # Filter and sort the compact covering index first. Loading every large
        # JSON payload in a dense city viewport caused hundreds of ms of cold IO,
        # even though only 501 records were ultimately returned.
        if "feature_map_sort" in _names(db):
            query = f"""WITH selected AS MATERIALIZED (
                SELECT f.id,f.date FROM locations l
                CROSS JOIN features f INDEXED BY feature_map_sort ON f.id=l.id
                WHERE {_WITHIN} ORDER BY f.date DESC,f.id LIMIT ?)
                SELECT f.payload FROM selected s JOIN features f ON f.id=s.id
                ORDER BY s.date DESC,s.id"""
        else:
            query = f"""SELECT f.payload FROM locations l JOIN features f ON f.id=l.id
            WHERE {_WITHIN} ORDER BY f.date DESC, f.id LIMIT ?"""
        rows = db.execute(
            query, (west, east, south, north, west, east, south, north, limit + 1)
        ).fetchall()
        return [json.loads(row[0]) for row in rows], metadata


def _prepare_country(db):
    """Small durable exact-centroid aggregates; never downloaded on navigation."""
    if "viewport_country" in _names(db):
        return
    west, south, east, north = _COUNTRY
    side = 22
    db.execute(
        "CREATE TABLE viewport_country(x INTEGER,y INTEGER,count INTEGER,lng REAL,lat REAL,id INTEGER,"
        "minlng REAL,maxlng REAL,minlat REAL,maxlat REAL)"
    )
    db.execute(
        "INSERT INTO viewport_country SELECT min(?,CAST((lng-?)/? AS INT)) AS gx,"
        "min(?,CAST((lat-?)/? AS INT)) AS gy,count(*),avg(lng),avg(lat),min(id),min(lng),max(lng),"
        "min(lat),max(lat) FROM features INDEXED BY feature_map_sort GROUP BY gx,gy ORDER BY gx,gy",
        (side - 1, west, (east - west) / side, side - 1, south, (north - south) / side),
    )


def _prepare_cells(db):
    """Exact source-object counts/sums at eleven nested regional resolutions."""
    if "viewport_cells_v1" in _names(db):
        return
    db.execute(
        "CREATE TABLE viewport_cells_v1(level INTEGER,x INTEGER,y INTEGER,count INTEGER,sumlng REAL,"
        "sumlat REAL,id INTEGER,minlng REAL,maxlng REAL,minlat REAL,maxlat REAL,PRIMARY KEY(level,x,y)) "
        "WITHOUT ROWID"
    )
    west, south, east, north = _COUNTRY
    n = 1024
    db.execute(
        "INSERT INTO viewport_cells_v1 SELECT 10,min(?,CAST((lng-?)/? AS INT)) AS gx,"
        "min(?,CAST((lat-?)/? AS INT)) AS gy,count(*),sum(lng),sum(lat),min(id),min(lng),max(lng),"
        "min(lat),max(lat) FROM features INDEXED BY feature_map_sort GROUP BY gx,gy",
        (n - 1, west, (east - west) / n, n - 1, south, (north - south) / n),
    )
    for level in range(9, -1, -1):
        db.execute(
            "INSERT INTO viewport_cells_v1 SELECT ?,x/2,y/2,sum(count),sum(sumlng),sum(sumlat),min(id),"
            "min(minlng),max(maxlng),min(minlat),max(maxlat) FROM viewport_cells_v1 WHERE level=? "
            "GROUP BY x/2,y/2",
            (level, level + 1),
        )


@dataclass(frozen=True)
class _Grid:
    """Equal cells counted from the south-west corner."""

    west: float
    south: float
    cell_width: float
    cell_height: float
    cells_per_side: int

    @classmethod
    def over(cls, bounds, cells_per_side):
        west, south, east, north = bounds
        return cls(
            west,
            south,
            (east - west) / cells_per_side,
            (north - south) / cells_per_side,
            cells_per_side,
        )

    def cell_range(self, bounds):
        """Inclusive (x0, x1, y0, y1) of the cells that meet ``bounds``."""
        west, south, east, north = bounds

        def index(offset, size):
            return max(0, min(self.cells_per_side - 1, math.floor(offset / size)))

        return (
            index(west - self.west, self.cell_width),
            index(east - self.west, self.cell_width),
            index(south - self.south, self.cell_height),
            index(north - self.south, self.cell_height),
        )

    def cell_bounds(self, x, y):
        return (
            self.west + x * self.cell_width,
            self.south + y * self.cell_height,
            self.west + (x + 1) * self.cell_width,
            self.south + (y + 1) * self.cell_height,
        )

    def clip(self, x, y, bounds):
        """The part of a cell inside ``bounds``."""
        left, bottom, right, top = self.cell_bounds(x, y)
        west, south, east, north = bounds
        return max(west, left), max(south, bottom), min(east, right), min(north, top)


def _finest_level(bounds, limit):
    """The finest prepared level whose cells over ``bounds`` still fit ``limit``."""
    for level in range(10, -1, -1):
        grid = _Grid.over(_COUNTRY, 2**level)
        x0, x1, y0, y1 = grid.cell_range(bounds)
        if (x1 - x0 + 1) * (y1 - y0 + 1) <= limit:
            break
    return level, grid


def _clipped_cell(db, grid, x, y, bounds):
    """Exact count, centroid, first ID and extent of a cell's objects inside ``bounds``."""
    left, bottom, right, top = grid.clip(x, y, bounds)
    last = grid.cells_per_side - 1
    # Exact coordinates and original grid identity remove both float32 RTree
    # padding and double counting on inclusive cell boundaries.
    return db.execute(
        "SELECT count(*),avg(f.lng),avg(f.lat),min(f.id),min(f.lng),max(f.lng),min(f.lat),max(f.lat) "
        "FROM locations l CROSS JOIN features f INDEXED BY feature_map_sort ON f.id=l.id WHERE "
        + _WITHIN
        + " AND min(?,CAST((f.lng-?)/? AS INT))=? AND min(?,CAST((f.lat-?)/? AS INT))=?",
        (
            *(left, right, bottom, top) * 2,
            *(last, grid.west, grid.cell_width, x),
            *(last, grid.south, grid.cell_height, y),
        ),
    ).fetchone()


def _regional_cells(db, bounds, limit, names):
    """(cells, grid) from the nested prepared resolutions, or None where they do not apply."""
    if "viewport_cells_v1" not in names:
        return None
    west, south, east, north = bounds
    level, grid = _finest_level(bounds, limit)
    # At street scales the finest prepared cells are still too coarse. Keep
    # adaptive raw-coordinate detail rather than freezing nearby points together.
    if level == 10 and (east - west < 4 * grid.cell_width or north - south < 4 * grid.cell_height):
        return None
    prepared = db.execute(
        "SELECT x,y,count,sumlng,sumlat,id,minlng,maxlng,minlat,maxlat FROM viewport_cells_v1 "
        "WHERE level=? AND x BETWEEN ? AND ? AND y BETWEEN ? AND ? ORDER BY x,y",
        (level, *grid.cell_range(bounds)),
    ).fetchall()
    cells = []
    for x, y, count, sumlng, sumlat, fid, minlng, maxlng, minlat, maxlat in prepared:
        if minlng >= west and maxlng <= east and minlat >= south and maxlat <= north:
            centroid = sumlng / count, sumlat / count
            cells.append((x, y, count, *centroid, fid, minlng, maxlng, minlat, maxlat))
        elif maxlng >= west and minlng <= east and maxlat >= south and minlat <= north:
            clipped = _clipped_cell(db, grid, x, y, bounds)
            if clipped[0]:
                cells.append((x, y, *clipped))
    return cells, grid


def _with_zoom(pair, zoom):
    result, source = pair
    if not result["aggregates"]:
        return pair
    expansion = min(24, math.floor(zoom) + 2)
    features = [
        {**f, "properties": {**f["properties"], "expansionZoom": expansion}}
        if f["properties"].get("aggregate")
        else f
        for f in result["features"]
    ]
    return {**result, "features": features}, source


def _detail(db, ids):
    rows = (
        db.execute(
            "SELECT payload FROM features WHERE id IN ("
            + ",".join("?" for _ in ids)
            + ") ORDER BY date DESC,id",
            ids,
        ).fetchall()
        if ids
        else []
    )
    # Legacy snapshots may predate uniqueness validation.
    features = list({str(f["id"]): f for f in (json.loads(row[0]) for row in rows)}.values())
    return {
        "features": features,
        "total": len(features),
        "aggregates": False,
        "mode": "detail",
        "detailComplete": True,
    }


def _aggregate_feature(cell, grid, bounds):
    x, y, count, lng, lat, _id, minlng, maxlng, minlat, maxlat = cell
    west, south, east, north = bounds
    left, bottom, right, top = grid.clip(x, y, bounds)
    return {
        "type": "Feature",
        "id": f"aggregate:{x}:{y}",
        "geometry": {
            "type": "Point",
            "coordinates": [max(west, min(east, lng)), max(south, min(north, lat))],
        },
        "properties": {
            "cluster": True,
            "aggregate": True,
            "count": count,
            "point_count": count,
            "title": f"{count} objekti",
            "coincident": minlng == maxlng and minlat == maxlat,
            "cellWest": left,
            "cellSouth": bottom,
            "cellEast": right,
            "cellNorth": top,
        },
    }


def _aggregates(db, cells, grid, bounds):
    """One point per cell; a cell with a single object shows that object itself."""
    singles = [cell[5] for cell in cells if cell[2] == 1]
    single_features = (
        {
            row[0]: json.loads(row[1])
            for row in db.execute(
                "SELECT id,payload FROM features WHERE id IN ("
                + ",".join("?" for _ in singles)
                + ")",
                singles,
            )
        }
        if singles
        else {}
    )
    features = [
        single_features[cell[5]] if cell[2] == 1 else _aggregate_feature(cell, grid, bounds)
        for cell in cells
    ]
    return {
        "features": features,
        "total": sum(cell[2] for cell in cells),
        "aggregates": any(f["properties"].get("aggregate") for f in features),
        "mode": "adaptive",
        "detailComplete": False,
    }


def _features_within(bounds, names):
    """FROM/WHERE clause and parameters selecting the objects inside ``bounds``."""
    west, south, east, north = bounds
    params = (west, east, south, north, west, east, south, north)
    # A covering coordinate index avoids loading large payloads just to count.
    if "feature_map_sort" not in names:
        return " FROM locations l CROSS JOIN features f ON f.id=l.id WHERE " + _WITHIN, params
    if (east - west) * (north - south) > 4:
        return (
            " FROM features f INDEXED BY feature_map_sort WHERE f.lng BETWEEN ? AND ? AND f.lat BETWEEN ? AND ?",
            (west, east, south, north),
        )
    return (
        " FROM locations l CROSS JOIN features f INDEXED BY feature_map_sort ON f.id=l.id WHERE "
        + _WITHIN,
        params,
    )


def _country_cells(db, bounds, limit, names):
    """(cells, grid) prepared for views containing the whole country, or None."""
    west, south, east, north = bounds
    covers_country = (
        west <= _COUNTRY[0]
        and south <= _COUNTRY[1]
        and east >= _COUNTRY[2]
        and north >= _COUNTRY[3]
    )
    if limit < 484 or not covers_country or "viewport_country" not in names:
        return None
    cells = db.execute("SELECT * FROM viewport_country ORDER BY x,y").fetchall()
    return cells, _Grid.over(_COUNTRY, math.isqrt(limit))


def _viewport_cells(db, bounds, limit, names):
    """(cells, grid) grouped from the raw coordinates inside ``bounds``."""
    grid = _Grid.over(bounds, max(1, math.isqrt(limit)))
    clause, params = _features_within(bounds, names)
    if "feature_source_identity" in names:
        count = "count(*)"
    else:
        count = "count(DISTINCT json_extract(f.payload,'$.id'))"
        clause = clause.replace(" INDEXED BY feature_map_sort", "")
    last = grid.cells_per_side - 1
    cells = db.execute(
        "SELECT min(?,CAST((f.lng-?)/? AS INT)) AS gx,min(?,CAST((f.lat-?)/? AS INT)) AS gy,"
        + count
        + ",avg(f.lng),avg(f.lat),min(f.id),min(f.lng),max(f.lng),min(f.lat),max(f.lat)"
        + clause
        + " GROUP BY gx,gy ORDER BY gx,gy",
        (last, grid.west, grid.cell_width, last, grid.south, grid.cell_height, *params),
    ).fetchall()
    return cells, grid


def _represent(db, bounds, limit):
    """Exact detail when it fits ``limit``, otherwise bounded viewport cells."""
    names = _names(db)
    prepared = _country_cells(db, bounds, limit, names)
    if prepared is None:
        prepared = _regional_cells(db, bounds, limit, names)
    if prepared is None or sum(cell[2] for cell in prepared[0]) <= limit:
        clause, params = _features_within(bounds, names)
        ids = db.execute("SELECT f.id" + clause + " LIMIT ?", (*params, limit + 1)).fetchall()
        if len(ids) <= limit:
            return _detail(db, [row[0] for row in ids])
    cells, grid = prepared or _viewport_cells(db, bounds, limit, names)
    return _aggregates(db, cells, grid, bounds)


def read_complete(kind, bounds, limit=500, zoom=14):
    """Every indexed object in the requested bounds has a visible representative.

    Dense views use bounded viewport cells instead of returning the first N rows.
    Cell centroids are averages of included records, so a clipped edge cell never
    moves its representative outside the requested viewport.
    """
    path = snapshot_path(kind)
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    limit = max(1, min(int(limit), 500))
    bounds = tuple(bounds)
    zoom = float(zoom)
    identity = (stat.st_ino, stat.st_mtime_ns, stat.st_size)
    key = (kind, *identity, bounds, limit)
    cached = _READ_CACHE.get(key)
    if cached is not None:
        return _with_zoom(cached, zoom)
    with _reader(path) as db:
        deadline = time.monotonic() + 4
        db.set_progress_handler(lambda: int(time.monotonic() > deadline), 10000)
        db.execute("BEGIN")
        source = json.loads(db.execute("SELECT value FROM metadata").fetchone()[0])
        result = _represent(db, bounds, limit)
    result.update(
        complete=True, limited=False, limit=limit, countScope="objects", coverageBounds=list(bounds)
    )
    pair = (result, source)
    current = path.stat()
    if (current.st_ino, current.st_mtime_ns, current.st_size) == identity:
        _READ_CACHE.put(key, pair)
    return _with_zoom(pair, zoom)


def is_refreshing(kind):
    """Whether a snapshot refresh job for this kind is running."""
    return _LOCKS[kind].locked()


def refresh(kind, builder):
    """Missing/stale snapshots refresh away from the map request; one job per kind."""
    path = snapshot_path(kind)
    if path.exists() and time.time() - path.stat().st_mtime < TTL:
        return
    if _RETRIES.get(kind, 0) > time.monotonic() or not _LOCKS[kind].acquire(blocking=False):
        return

    def work():
        try:
            builder(kind)
        except Exception:
            # Preserve the last complete snapshot and avoid hammering a failed source.
            logging.getLogger(__name__).exception("Map snapshot refresh failed: %s", kind)
            _RETRIES[kind] = time.monotonic() + 300
        finally:
            _LOCKS[kind].release()

    threading.Thread(target=work, name="map-index-" + kind, daemon=True).start()


if __name__ == "__main__":
    import argparse
    from concurrent.futures import ThreadPoolExecutor

    from .property_source import build_property_snapshot

    parser = argparse.ArgumentParser(
        description="Prepare durable official map point indexes before serving traffic."
    )
    # No default list here: argparse in Python 3.13 refuses it together with choices.
    parser.add_argument("kinds", nargs="*", choices=sorted(KINDS), help="Default: all")
    args = parser.parse_args()

    def build(kind):
        started = time.monotonic()
        count = build_property_snapshot(kind)
        print(f"{kind}: {count} objects, {time.monotonic() - started:.1f}s", flush=True)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(build, args.kinds or sorted(KINDS)))
