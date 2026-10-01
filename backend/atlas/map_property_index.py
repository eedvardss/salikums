"""Durable, atomically published spatial snapshots of the six public point layers.

Only normalized map features are retained. No owner/person fields are imported.
The serving path never downloads records or deserializes a national collection.
"""
from collections import OrderedDict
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
_READ_CACHE = OrderedDict()
_READ_LOCK = threading.Lock()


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
            db.execute("CREATE UNIQUE INDEX feature_source_identity ON features(json_extract(payload, '$.id'))")
            db.execute('CREATE INDEX feature_date ON features(date)')
            db.execute('CREATE INDEX feature_map_sort ON features(id,lng,lat,date)')
            _prepare_country(db)
            _prepare_cells(db)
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


_COUNTRY=(20.9,55.6,28.3,58.15)


def _prepare_country(db):
    """Small durable exact-centroid aggregates; never downloaded on navigation."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='viewport_country'").fetchone():return
    west,south,east,north=_COUNTRY;side=22;dx=(east-west)/side;dy=(north-south)/side
    db.execute('CREATE TABLE viewport_country(x INTEGER,y INTEGER,count INTEGER,lng REAL,lat REAL,id INTEGER,minlng REAL,maxlng REAL,minlat REAL,maxlat REAL)')
    db.execute('INSERT INTO viewport_country SELECT min(?,CAST((lng-?)/? AS INT)) AS gx,min(?,CAST((lat-?)/? AS INT)) AS gy,count(*),avg(lng),avg(lat),min(id),min(lng),max(lng),min(lat),max(lat) FROM features INDEXED BY feature_map_sort GROUP BY gx,gy ORDER BY gx,gy',
               (side-1,west,dx,side-1,south,dy))



def _prepare_cells(db):
    """Exact source-object counts/sums at eleven nested regional resolutions."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='viewport_cells_v1'").fetchone():return
    db.execute('CREATE TABLE viewport_cells_v1(level INTEGER,x INTEGER,y INTEGER,count INTEGER,sumlng REAL,sumlat REAL,id INTEGER,minlng REAL,maxlng REAL,minlat REAL,maxlat REAL,PRIMARY KEY(level,x,y)) WITHOUT ROWID')
    west,south,east,north=_COUNTRY;n=1024;dx=(east-west)/n;dy=(north-south)/n
    db.execute('INSERT INTO viewport_cells_v1 SELECT 10,min(?,CAST((lng-?)/? AS INT)) AS gx,min(?,CAST((lat-?)/? AS INT)) AS gy,count(*),sum(lng),sum(lat),min(id),min(lng),max(lng),min(lat),max(lat) FROM features INDEXED BY feature_map_sort GROUP BY gx,gy',
               (n-1,west,dx,n-1,south,dy))
    for level in range(9,-1,-1):
        db.execute('INSERT INTO viewport_cells_v1 SELECT ?,x/2,y/2,sum(count),sum(sumlng),sum(sumlat),min(id),min(minlng),max(maxlng),min(minlat),max(maxlat) FROM viewport_cells_v1 WHERE level=? GROUP BY x/2,y/2',(level,level+1))


def _regional_rows(db,bounds,limit):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='viewport_cells_v1'").fetchone():return None
    west,south,east,north=bounds;cw,cs,ce,cn=_COUNTRY
    for level in range(10,-1,-1):
        n=2**level;dx=(ce-cw)/n;dy=(cn-cs)/n
        x0=max(0,min(n-1,math.floor((west-cw)/dx)));x1=max(0,min(n-1,math.floor((east-cw)/dx)))
        y0=max(0,min(n-1,math.floor((south-cs)/dy)));y1=max(0,min(n-1,math.floor((north-cs)/dy)))
        if (x1-x0+1)*(y1-y0+1)<=limit:break
    # At street scales the finest prepared cells are still too coarse. Keep
    # adaptive raw-coordinate detail rather than freezing nearby points together.
    if level==10 and (east-west<4*dx or north-south<4*dy):return None
    cells=db.execute('SELECT x,y,count,sumlng,sumlat,id,minlng,maxlng,minlat,maxlat FROM viewport_cells_v1 WHERE level=? AND x BETWEEN ? AND ? AND y BETWEEN ? AND ? ORDER BY x,y',(level,x0,x1,y0,y1)).fetchall()
    rows=[]
    for x,y,count,sumlng,sumlat,fid,minlng,maxlng,minlat,maxlat in cells:
        if minlng>=west and maxlng<=east and minlat>=south and maxlat<=north:
            rows.append((x,y,count,sumlng/count,sumlat/count,fid,minlng,maxlng,minlat,maxlat));continue
        if maxlng<west or minlng>east or maxlat<south or minlat>north:continue
        left=max(west,cw+x*dx);right=min(east,cw+(x+1)*dx);bottom=max(south,cs+y*dy);top=min(north,cs+(y+1)*dy)
        # Exact coordinates and original grid identity remove both float32 RTree
        # padding and double counting on inclusive cell boundaries.
        row=db.execute('SELECT count(*),avg(f.lng),avg(f.lat),min(f.id),min(f.lng),max(f.lng),min(f.lat),max(f.lat) FROM locations l CROSS JOIN features f INDEXED BY feature_map_sort ON f.id=l.id WHERE l.east>=? AND l.west<=? AND l.north>=? AND l.south<=? AND f.lng BETWEEN ? AND ? AND f.lat BETWEEN ? AND ? AND min(?,CAST((f.lng-?)/? AS INT))=? AND min(?,CAST((f.lat-?)/? AS INT))=?',
                       (left,right,bottom,top,left,right,bottom,top,n-1,cw,dx,x,n-1,cs,dy,y)).fetchone()
        if row[0]:rows.append((x,y,*row))
    return rows,(cw,cs,ce,cn),dx,dy


def _with_zoom(pair,zoom):
    result,source=pair
    if not result['aggregates']:return pair
    features=[{**f,'properties':{**f['properties'],'expansionZoom':min(24,math.floor(zoom)+2)}} if f['properties'].get('aggregate') else f for f in result['features']]
    return {**result,'features':features},source


def read_complete(kind,bounds,limit=500,zoom=14):
    """Every indexed object in the requested bounds has a visible representative.

    Dense views use bounded viewport cells instead of returning the first N rows.
    Cell centroids are averages of included records, so a clipped edge cell never
    moves its representative outside the requested viewport.
    """
    path=_path(kind)
    try:stat=path.stat()
    except FileNotFoundError:return None
    limit=max(1,min(int(limit),500));bounds=tuple(bounds);zoom=float(zoom)
    key=(kind,stat.st_ino,stat.st_mtime_ns,stat.st_size,bounds,limit)
    with _READ_LOCK:
        cached=_READ_CACHE.get(key)
        if cached is not None:
            _READ_CACHE.move_to_end(key);return _with_zoom(cached,zoom)
    west,south,east,north=bounds
    with closing(sqlite3.connect(f'file:{path}?mode=ro',uri=True,timeout=2)) as db:
        deadline=time.monotonic()+4
        db.set_progress_handler(lambda:int(time.monotonic()>deadline),10000)
        db.execute('BEGIN')
        source=json.loads(db.execute('SELECT value FROM metadata').fetchone()[0])
        where='l.east>=? AND l.west<=? AND l.north>=? AND l.south<=? AND f.lng BETWEEN ? AND ? AND f.lat BETWEEN ? AND ?'
        params=(west,east,south,north,west,east,south,north)
        base=' FROM locations l CROSS JOIN features f ON f.id=l.id WHERE '+where
        # A covering coordinate index avoids loading large payloads just to count.
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='feature_map_sort'").fetchone():
            base=' FROM locations l CROSS JOIN features f INDEXED BY feature_map_sort ON f.id=l.id WHERE '+where
            if (east-west)*(north-south)>4:
                base=' FROM features f INDEXED BY feature_map_sort WHERE f.lng BETWEEN ? AND ? AND f.lat BETWEEN ? AND ?'
                params=(west,east,south,north)
        country_rows=None
        if limit>=484 and west<=_COUNTRY[0] and south<=_COUNTRY[1] and east>=_COUNTRY[2] and north>=_COUNTRY[3] and db.execute("SELECT 1 FROM sqlite_master WHERE name='viewport_country'").fetchone():
            country_rows=db.execute('SELECT * FROM viewport_country ORDER BY x,y').fetchall()
        prepared=_regional_rows(db,bounds,limit) if country_rows is None else None
        if prepared is not None:country_rows=prepared[0]
        identities=[None]*(limit+1) if country_rows and sum(row[2] for row in country_rows)>limit else db.execute('SELECT f.id'+base+' LIMIT ?',(*params,limit+1)).fetchall()
        if len(identities)<=limit:
            ids=[row[0] for row in identities]
            rows=db.execute('SELECT payload FROM features WHERE id IN ('+','.join('?' for _ in ids)+') ORDER BY date DESC,id',ids).fetchall() if ids else []
            features=[json.loads(row[0]) for row in rows]
            # Legacy snapshots may predate uniqueness validation.
            features=list({str(f['id']):f for f in features}.values())
            result={'features':features,'total':len(features),'aggregates':False,'mode':'detail','detailComplete':True}
        else:
            side=max(1,math.isqrt(limit));cw,cs,ce,cn=_COUNTRY if country_rows is not None else bounds
            dx=(ce-cw)/side;dy=(cn-cs)/side
            if prepared is not None:_,(cw,cs,ce,cn),dx,dy=prepared
            unique=bool(db.execute("SELECT 1 FROM sqlite_master WHERE name='feature_source_identity'").fetchone())
            count='count(*)' if unique else "count(DISTINCT json_extract(f.payload,'$.id'))"
            if not unique:base=base.replace(' INDEXED BY feature_map_sort','')
            query=('SELECT min(?,CAST((f.lng-?)/? AS INT)) AS gx,min(?,CAST((f.lat-?)/? AS INT)) AS gy,'+count+
                   ',avg(f.lng),avg(f.lat),min(f.id),min(f.lng),max(f.lng),min(f.lat),max(f.lat)'+base+' GROUP BY gx,gy ORDER BY gx,gy')
            rows=country_rows if country_rows is not None else db.execute(query,(side-1,west,dx,side-1,south,dy,*params)).fetchall()
            singles=[row[5] for row in rows if row[2]==1]
            single_features={row[0]:json.loads(row[1]) for row in db.execute('SELECT id,payload FROM features WHERE id IN ('+','.join('?' for _ in singles)+')',singles)} if singles else {}
            features=[]
            for x,y,count,lng,lat,fid,minlng,maxlng,minlat,maxlat in rows:
                if count==1:features.append(single_features[fid]);continue
                features.append({'type':'Feature','id':f'aggregate:{x}:{y}',
                    'geometry':{'type':'Point','coordinates':[max(west,min(east,lng)),max(south,min(north,lat))]},
                    'properties':{'cluster':True,'aggregate':True,'count':count,'point_count':count,'title':f'{count} objekti',
                        'coincident':minlng==maxlng and minlat==maxlat,
                        'cellWest':max(west,cw+x*dx),'cellSouth':max(south,cs+y*dy),
                        'cellEast':min(east,cw+(x+1)*dx),'cellNorth':min(north,cs+(y+1)*dy)}})
            result={'features':features,'total':sum(row[2] for row in rows),'aggregates':any(f['properties'].get('aggregate') for f in features),
                    'mode':'adaptive','detailComplete':False}
        result.update(complete=True,limited=False,limit=limit,countScope='objects',coverageBounds=list(bounds))
        pair=(result,source)
    current=path.stat()
    if (current.st_ino,current.st_mtime_ns,current.st_size)!=(stat.st_ino,stat.st_mtime_ns,stat.st_size):return _with_zoom(pair,zoom)
    with _READ_LOCK:
        _READ_CACHE[key]=pair;_READ_CACHE.move_to_end(key)
        while len(_READ_CACHE)>32:_READ_CACHE.popitem(last=False)
    return _with_zoom(pair,zoom)


def prepare_query_index(kind):
    """One-time, local migration for already complete point snapshots."""
    path = _path(kind)
    if path.exists():
        with closing(sqlite3.connect(path, timeout=30)) as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE INDEX IF NOT EXISTS feature_map_sort ON features(id,lng,lat,date)')
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS feature_source_identity ON features(json_extract(payload, '$.id'))")
            _prepare_country(db)
            _prepare_cells(db)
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
