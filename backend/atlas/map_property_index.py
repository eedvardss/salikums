"""Durable, atomically published spatial snapshots of the six public point layers.

Only normalized map features are retained. No owner/person fields are imported.
The serving path never downloads records or deserializes a national collection.
"""
from contextlib import closing
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sqlite3
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parents[2] / '.runtime' / 'map-property-index'
KINDS = frozenset(('newBuildings', 'reconstruction', 'demolition', 'apartmentTransactions', 'landTransactions', 'houseTransactions'))
MAX_ROWS = 2_000_000
MAX_BYTES = 800 * 1024 * 1024
TTL = 24 * 3600
_LOCKS = {kind: threading.Lock() for kind in KINDS}
_RETRIES = {}


def _path(kind):
    if kind not in KINDS:
        raise ValueError('Unsupported snapshot kind')
    return ROOT / (kind + '.sqlite')


def publish(kind, pages, source):
    """A process-wide file lock also prevents duplicate multi-worker imports."""
    import fcntl
    path = _path(kind)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix('.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return None
        try:
            return _publish(kind, pages, source)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def _publish(kind, pages, source):
    """Publish only after every bounded source page has successfully completed."""
    path = _path(kind)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.' + uuid.uuid4().hex + '.tmp')
    count = size = 0
    started = datetime.now(timezone.utc).isoformat()
    try:
        with closing(sqlite3.connect(temp)) as db:
            db.executescript('''CREATE TABLE features (id INTEGER PRIMARY KEY, payload TEXT NOT NULL, date TEXT NOT NULL, lng REAL NOT NULL, lat REAL NOT NULL);
                CREATE VIRTUAL TABLE locations USING rtree(id, west, east, south, north);
                CREATE TABLE metadata (value TEXT NOT NULL);
                CREATE TABLE overview (dx REAL, dy REAL, x INTEGER, y INTEGER, count INTEGER, PRIMARY KEY(dx, dy, x, y));''')
            for features in pages:
                for feature in features:
                    lng, lat = feature['geometry']['coordinates']
                    if not (math.isfinite(lng) and math.isfinite(lat) and 20.9 <= lng <= 28.3 and 55.6 <= lat <= 58.15):
                        raise ValueError('Invalid source geometry')
                    payload = json.dumps(feature, ensure_ascii=False, allow_nan=False)
                    count += 1
                    size += len(payload.encode())
                    if count > MAX_ROWS or size > MAX_BYTES:
                        raise ValueError('Spatial snapshot exceeds resource budget')
                    db.execute('INSERT INTO features VALUES (?, ?, ?, ?, ?)', (count, payload, feature['properties'].get('transactionDate', ''), lng, lat))
                    db.execute('INSERT INTO locations VALUES (?, ?, ?, ?, ?)', (count, lng, lng, lat, lat))
                db.commit()
            metadata = dict(source, fetchedAt=started, indexedAt=datetime.now(timezone.utc).isoformat(), delivery='local-spatial-index')
            db.execute('INSERT INTO metadata VALUES (?)', (json.dumps(metadata),))
            db.execute('CREATE INDEX feature_date ON features(date)')
            db.execute('CREATE INDEX feature_map_sort ON features(id,lng,lat,date)')
            for dx, dy in ((.25, .15), (.1, .06)):
                db.execute("INSERT INTO overview SELECT ?, ?, CAST(lng / ? AS INT), CAST(lat / ? AS INT), count(DISTINCT json_extract(payload, '$.id')) FROM features GROUP BY 3, 4", (dx, dy, dx, dy))
            db.commit()
        os.replace(temp, path)
        return count
    finally:
        temp.unlink(missing_ok=True)


def read(kind, bounds, limit, grid=None):
    path = _path(kind)
    if not path.exists():
        return None
    with closing(sqlite3.connect(f'file:{path}?mode=ro', uri=True, timeout=2)) as db:
        metadata = json.loads(db.execute('SELECT value FROM metadata').fetchone()[0])
        if grid is not None:
            dx, dy = grid
            try:
                rows = db.execute('SELECT x, y, count FROM overview WHERE dx=? AND dy=? ORDER BY x, y', (dx, dy)).fetchall()
            except sqlite3.OperationalError:
                # Existing snapshots from the first version remain readable.
                rows = db.execute("SELECT CAST(lng / ? AS INT), CAST(lat / ? AS INT), count(DISTINCT json_extract(payload, '$.id')) FROM features GROUP BY 1, 2 ORDER BY 1, 2", (dx, dy)).fetchall()
            return [{'x': x, 'y': y, 'count': count} for x, y, count in rows], metadata
        west, south, east, north = bounds
        predicates = '''l.east >= ? AND l.west <= ? AND l.north >= ? AND l.south <= ?
            AND f.lng BETWEEN ? AND ? AND f.lat BETWEEN ? AND ?'''
        # Filter and sort the compact covering index first. Loading every large
        # JSON payload in a dense city viewport caused hundreds of ms of cold IO,
        # even though only 501 records were ultimately returned.
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='feature_map_sort'").fetchone():
            query = '''WITH selected AS MATERIALIZED (
                SELECT f.id,f.date FROM locations l
                CROSS JOIN features f INDEXED BY feature_map_sort ON f.id=l.id
                WHERE ''' + predicates + ''' ORDER BY f.date DESC,f.id LIMIT ?)
                SELECT f.payload FROM selected s JOIN features f ON f.id=s.id
                ORDER BY s.date DESC,s.id'''
        else:
            query = '''SELECT f.payload FROM locations l JOIN features f ON f.id=l.id
            WHERE l.east >= ? AND l.west <= ? AND l.north >= ? AND l.south <= ?
            AND f.lng BETWEEN ? AND ? AND f.lat BETWEEN ? AND ?
            ORDER BY f.date DESC, f.id LIMIT ?'''
        rows = db.execute(query, (west, east, south, north, west, east, south, north, limit + 1)).fetchall()
        # Exact REAL-coordinate predicates above correct RTree float32 rounding.
        features = [json.loads(row[0]) for row in rows]
        return features, metadata


def prepare_query_index(kind):
    """One-time, local migration for already complete point snapshots."""
    path = _path(kind)
    if path.exists():
        with closing(sqlite3.connect(path, timeout=30)) as db:
            db.execute('CREATE INDEX IF NOT EXISTS feature_map_sort ON features(id,lng,lat,date)')
            db.commit()


def refresh(kind, builder):
    """Missing/stale snapshots refresh away from the map request; one job per kind."""
    path = _path(kind)
    if path.exists() and time.time() - path.stat().st_mtime < TTL:
        return
    if _RETRIES.get(kind, 0) > time.monotonic() or not _LOCKS[kind].acquire(blocking=False):
        return
    def work():
        try:
            builder(kind)
        except Exception:
            # Preserve the last complete snapshot and avoid hammering a failed source.
            import logging
            logging.getLogger(__name__).exception('Map snapshot refresh failed: %s', kind)
            _RETRIES[kind] = time.monotonic() + 300
        finally:
            _LOCKS[kind].release()
    threading.Thread(target=work, name='map-index-' + kind, daemon=True).start()


if __name__ == '__main__':
    import argparse
    from concurrent.futures import ThreadPoolExecutor
    from .map_property_layers import build_property_snapshot
    parser = argparse.ArgumentParser(description='Prepare durable official map point indexes before serving traffic.')
    parser.add_argument('kinds', nargs='*', choices=sorted(KINDS), default=sorted(KINDS))
    args = parser.parse_args()
    def build(kind):
        started = time.monotonic()
        count = build_property_snapshot(kind)
        print(f'{kind}: {count} objects, {time.monotonic() - started:.1f}s', flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(build, args.kinds))
