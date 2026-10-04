"""Shared exact-source geometry store and native vector tiles; isolated from company DB."""
import asyncio
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import partial
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
import tempfile
import threading
import time

from fastapi import HTTPException, Response
import mapbox_vector_tile
from shapely import from_wkb, to_wkb, make_valid
from shapely.geometry import box
from shapely.errors import GEOSException
from shapely.ops import unary_union

WORLD=20037508.342789244
EXTENT=8192
RENDER_VERSION='native-2'
# Fast prepared-file reads never wait behind per-source geometry encoding.
_READ_POOL=ThreadPoolExecutor(max_workers=4,thread_name_prefix='vector-cache-read')
SCHEMA='''
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE layers(kind TEXT PRIMARY KEY,metadata TEXT NOT NULL);
CREATE TABLE features(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,source_id TEXT NOT NULL,
 geometry BLOB NOT NULL,overview BLOB NOT NULL,area REAL NOT NULL,properties TEXT NOT NULL,
 UNIQUE(kind,source_id));
CREATE VIRTUAL TABLE spatial USING rtree(id,minx,maxx,miny,maxy);
CREATE INDEX feature_kind ON features(kind);
CREATE INDEX feature_area ON features(area);
'''


def tile_bounds(z,x,y,maxzoom=16):
    if not 4<=z<=maxzoom or not 0<=x<2**z or not 0<=y<2**z:
        raise HTTPException(400,'Nederīga kartes koordināta.')
    width=WORLD*2/2**z;left=-WORLD+x*width;top=WORLD-y*width
    return left,top-width,left+width,top


def geometry_parts(geom):
    if geom.is_empty:return []
    if geom.geom_type=='GeometryCollection':
        return [part for item in geom.geoms for part in geometry_parts(item)]
    return [geom]


def geographic_bounds(extent):
    """Outward-rounded geographic coverage, including a one-metre safety margin."""
    if not extent or any(value is None or not math.isfinite(value) for value in extent):return None
    west,south,east,north=extent
    longitude=lambda x:x/WORLD*180
    latitude=lambda y:math.degrees(math.atan(math.sinh(y/WORLD*math.pi)))
    return [math.floor(longitude(west-1)*1e6)/1e6, math.floor(latitude(south-1)*1e6)/1e6,
            math.ceil(longitude(east+1)*1e6)/1e6, math.ceil(latitude(north+1)*1e6)/1e6]


def backfill_geographic_bounds(path):
    """Explicit offline metadata migration; never scans the RTree on requests."""
    with sqlite3.connect(f'file:{Path(path)}?mode=rw',uri=True) as db:
        db.execute('BEGIN IMMEDIATE')
        metadata=dict(db.execute('SELECT key,value FROM metadata'))
        if metadata.get('complete')!='true':raise ValueError('Complete vector snapshot required')
        extent=db.execute('SELECT min(minx),min(miny),max(maxx),max(maxy) FROM spatial').fetchone()
        bounds=geographic_bounds(extent)
        if bounds is None:raise ValueError('Snapshot has no spatial coverage')
        db.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',('geographic_bounds',json.dumps(bounds)))
    return bounds


def publish_snapshot(path,layer_metadata,features):
    """Stream EPSG3857 Shapely features into a new DB; publish only after success.

    Each item is {kind,source_id,geometry,properties:{}}. Kind metadata must describe
    only fully fetched sources; partial/failed sources are not published. Generator
    exceptions and duplicate source identifiers leave the previous DB untouched.
    """
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if not layer_metadata or any(not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,63}',kind) for kind in layer_metadata):
        raise ValueError('Invalid vector layer names')
    if any(meta.get('complete') is False for meta in layer_metadata.values()):
        raise ValueError('Cannot publish an incomplete layer')
    handle=tempfile.NamedTemporaryFile(prefix=path.stem+'-stage-',suffix='.sqlite',dir=path.parent,delete=False)
    stage=Path(handle.name);handle.close()
    db=sqlite3.connect(stage)
    counts={kind:0 for kind in layer_metadata};repairs={kind:0 for kind in layer_metadata}
    extent=None
    digest=hashlib.sha256()
    try:
        db.execute('PRAGMA journal_mode=OFF');db.executescript(SCHEMA)
        for item in features:
            kind=item['kind']
            if kind not in layer_metadata:raise ValueError('Unlisted source layer')
            source_id=str(item['source_id'])
            if not source_id or len(source_id)>160:raise ValueError('Invalid source identity')
            geom=item['geometry']
            if geom is None or geom.is_empty:raise ValueError('Missing source geometry')
            if not geom.is_valid:
                geom=make_valid(geom);repairs[kind]+=1
            if geom.is_empty:raise ValueError('Unusable repaired geometry')
            bounds=geom.bounds
            if not all(math.isfinite(v) for v in bounds) or not (1900000<=bounds[0]<=bounds[2]<=3500000 and 7000000<=bounds[1]<=bounds[3]<=8500000):
                raise ValueError('Source geometry outside Latvia import envelope')
            extent=bounds if extent is None else (min(extent[0],bounds[0]),min(extent[1],bounds[1]),max(extent[2],bounds[2]),max(extent[3],bounds[3]))
            props=item.get('properties') or {}
            if not isinstance(props,dict) or len(props)>24:raise ValueError('Too many tile properties')
            for key,value in props.items():
                if not isinstance(key,str) or len(key)>64 or not isinstance(value,(str,int,float,bool,type(None))) or isinstance(value,str) and len(value)>500 or isinstance(value,float) and not math.isfinite(value):
                    raise ValueError('Invalid tile property')
            props={k:v for k,v in props.items() if v is not None}
            encoded=json.dumps(props,separators=(',',':'),sort_keys=True)
            visibility=item.get('visibility_area')
            if visibility is not None and (type(visibility) not in (int,float) or not math.isfinite(visibility) or visibility<0):
                raise ValueError('Invalid parent visibility area')
            priority=max(geom.area,visibility) if visibility is not None else geom.area
            raw=to_wkb(geom)
            # This copy is only a national-scale drawing aid. Exact source WKB is
            # always retained and used at detail scales and for object lookup.
            overview=to_wkb(geom.simplify(60,preserve_topology=True))
            cursor=db.execute('INSERT INTO features(kind,source_id,geometry,overview,area,properties) VALUES(?,?,?,?,?,?)',
                              (kind,source_id,raw,overview,priority,encoded))
            db.execute('INSERT INTO spatial VALUES(?,?,?,?,?)',(cursor.lastrowid,bounds[0],bounds[2],bounds[1],bounds[3]))
            counts[kind]+=1
            digest.update(kind.encode()+b'\0'+source_id.encode()+b'\0'+raw+encoded.encode())
            if visibility is not None:digest.update(b'visibility-area:'+repr(priority).encode())
            if sum(counts.values())%5000==0:db.commit()
        for kind,meta in layer_metadata.items():
            full={**meta,'id':kind,'sourceLayer':kind,'complete':True,'featureCount':counts[kind],'repairedGeometries':repairs[kind]}
            db.execute('INSERT INTO layers VALUES(?,?)',(kind,json.dumps(full,separators=(',',':'))))
        snapshot=digest.hexdigest()[:24]
        db.executemany('INSERT INTO metadata VALUES(?,?)',[('complete','true'),('generation',snapshot)])
        if extent is not None:db.execute('INSERT INTO metadata VALUES(?,?)',('geographic_bounds',json.dumps(geographic_bounds(extent))))
        db.commit();db.execute('PRAGMA optimize');db.close()
        stage.replace(path)
        return {'generation':snapshot,'counts':counts,'repairedGeometries':repairs}
    except Exception:
        db.close()
        stage.unlink(missing_ok=True)
        raise


class VectorStore:
    def __init__(self,path,layer_names,tile_prefix, *, maxzoom=16,tight_bounds=False):
        self.path=Path(path);self.layer_names=tuple(layer_names);self.tile_prefix=tile_prefix.rstrip('/');self.maxzoom=maxzoom
        self.tight_bounds=tight_bounds
        self.cache=OrderedDict();self.lock=threading.Lock();self.flights={};self.encoding=0
        self.pool=ThreadPoolExecutor(max_workers=3,thread_name_prefix='local-vector')
        self.disk_lock=threading.Lock();self.disk_ready=False

    @contextmanager
    def connect(self):
        if not self.path.is_file():raise HTTPException(503,'Vektoru dati vēl nav sagatavoti.')
        db=sqlite3.connect(f'file:{self.path}?mode=ro',uri=True,timeout=2)
        db.execute('PRAGMA query_only=ON')
        try:yield db
        finally:db.close()

    def generation(self,snapshot):
        return hashlib.sha256(f'{snapshot}:{RENDER_VERSION}:{self.maxzoom}'.encode()).hexdigest()[:16]

    def manifest(self):
        if not self.path.is_file():return {'available':False,'complete':False,'layers':[]}
        with self.connect() as db:
            metadata=dict(db.execute('SELECT key,value FROM metadata'))
            layers=[json.loads(row[0]) for row in db.execute('SELECT metadata FROM layers ORDER BY kind')]
        complete=metadata.get('complete')=='true'
        bounds=[20.8,55.5,28.4,58.2]
        if self.tight_bounds:
            try:
                candidate=json.loads(metadata.get('geographic_bounds','null'))
                if (isinstance(candidate,list) and len(candidate)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in candidate)
                    and -180<=candidate[0]<candidate[2]<=180 and -85.1<=candidate[1]<candidate[3]<=85.1):bounds=candidate
            except (ValueError,TypeError):pass
        generation=self.generation(metadata.get('generation',''))
        tiles=[f'{self.tile_prefix}/{generation}/{{z}}/{{x}}/{{y}}.mvt']
        return {'available':complete,'complete':complete,'generation':generation,'tiles':tiles,'minzoom':4,
                'maxzoom':self.maxzoom,'overviewGeneralized':True,'bounds':bounds,
                'layers':[{**layer,'available':complete,'generation':generation,'tiles':tiles,'minzoom':4,'maxzoom':self.maxzoom,'bounds':bounds} for layer in layers]}

    def encode(self,db,z,x,y):
        bounds=tile_bounds(z,x,y,self.maxzoom);span=bounds[2]-bounds[0]
        unit=span/EXTENT;clip=box(*bounds).buffer(unit*16)
        columns='SELECT f.id,f.kind,f.source_id,CASE WHEN ? THEN f.overview ELSE f.geometry END,f.properties'
        predicates='s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=?'
        params=(z<10,clip.bounds[2],clip.bounds[0],clip.bounds[3],clip.bounds[1])
        threshold=(span/256)**2*.15 if z<13 else 0
        if z<10 and db.execute("SELECT 1 FROM sqlite_master WHERE name='feature_area'").fetchone():
            if z>=8:
                # At regional scales the spatial window is far more selective
                # than the global area range, especially for millions of forests.
                # Preserve area-index order exactly so immutable bytes stay valid.
                base=columns+' FROM spatial s CROSS JOIN features f ON f.id=s.id WHERE '+predicates
                query='SELECT * FROM ('+base+' AND f.area>=? ORDER BY f.area,f.id) UNION ALL SELECT * FROM ('+base+' AND f.area=0 ORDER BY f.id)'
            else:
                base=columns+' FROM features f INDEXED BY feature_area CROSS JOIN spatial s ON s.id=f.id WHERE '+predicates
                query=base+' AND f.area>=? UNION ALL '+base+' AND f.area=0'
            params=(*params,threshold,*params)
        else:
            query=columns+' FROM spatial s JOIN features f ON f.id=s.id WHERE '+predicates+' AND (f.area=0 OR f.area>=?)'
            params=(*params,threshold)
        layers={kind:[] for kind in self.layer_names};point_cells={kind:set() for kind in self.layer_names}
        for fid,kind,source_id,raw,props in db.execute(query,params):
            if kind not in layers:continue
            geometry=from_wkb(raw)
            try:geometry=geometry.intersection(clip)
            except GEOSException:geometry=make_valid(geometry).intersection(clip)
            for part in geometry_parts(geometry):
                if z<14 and part.geom_type not in ('Point','MultiPoint'):
                    part=part.simplify(span/256*.12,preserve_topology=True)
                if part.is_empty:continue
                if z<11 and part.geom_type=='Point':
                    cell=(int((part.x-bounds[0])/(span/512)),int((part.y-bounds[1])/(span/512)))
                    if cell in point_cells[kind]:continue
                    point_cells[kind].add(cell)
                layers[kind].append({'id':fid,'geometry':part,'properties':{**json.loads(props),'source_id':source_id,'kind':kind}})
        return gzip.compress(mapbox_vector_tile.encode([{'name':kind,'features':features} for kind,features in layers.items()],
            default_options={'quantize_bounds':bounds,'extents':EXTENT}),compresslevel=3,mtime=0)

    @contextmanager
    def detail_cache(self):
        cache_path=self.path.with_suffix('.tiles.sqlite')
        with self.disk_lock:
            db=sqlite3.connect(cache_path,timeout=3)
            try:
                if not self.disk_ready:
                    db.execute('PRAGMA journal_mode=WAL')
                    db.execute('CREATE TABLE IF NOT EXISTS tiles(key TEXT PRIMARY KEY,data BLOB NOT NULL,touched REAL NOT NULL)')
                    db.execute('CREATE INDEX IF NOT EXISTS touched ON tiles(touched)')
                    self.disk_ready=True
                yield db
                db.commit()
            finally:db.close()

    def detail_get(self,key):
        cache_path=self.path.with_suffix('.tiles.sqlite')
        if not cache_path.is_file():return None
        try:
            # WAL readers need neither the writer mutex nor a write transaction.
            # A busy detail writer must not occupy all shared cache-read threads.
            db=sqlite3.connect(f'file:{cache_path}?mode=ro',uri=True,timeout=0)
            try:row=db.execute('SELECT data,touched FROM tiles WHERE key=?',(key,)).fetchone()
            finally:db.close()
            if row:
                # Refresh LRU age opportunistically, at most once per minute.
                # A skipped touch only affects eviction priority, never delivery.
                if time.time()-row[1]>60 and self.disk_lock.acquire(blocking=False):
                    try:
                        touch=sqlite3.connect(f'file:{cache_path}?mode=rw',uri=True,timeout=0)
                        try:
                            touch.execute('UPDATE tiles SET touched=? WHERE key=?',(time.time(),key));touch.commit()
                        finally:touch.close()
                    except (OSError,sqlite3.Error):pass
                    finally:self.disk_lock.release()
                return row[0]
        except (OSError,sqlite3.Error):pass
        return None

    # Generated z11+ tiles persist across restarts and warm-up runs. The old
    # 2048-tile/64 MB bound evicted whatever a user had just looked at.
    # Concurrent requests/encodings accepted before answering 503 (busy).
    MAX_FLIGHTS=4096
    MAX_ENCODING=1024
    DETAIL_MAX_TILES=800_000
    DETAIL_MAX_BYTES=6*1024**3

    def detail_put(self,key,data):
        try:
            with self.detail_cache() as db:
                old=db.execute('SELECT length(data) FROM tiles WHERE key=?',(key,)).fetchone()
                db.execute('INSERT OR REPLACE INTO tiles VALUES(?,?,?)',(key,data,time.time()))
                stats=getattr(self,'_detail_stats',None)
                if stats is None:
                    count,size=db.execute('SELECT count(*),coalesce(sum(length(data)),0) FROM tiles').fetchone()
                else:
                    count=stats[0]+(0 if old else 1);size=stats[1]+len(data)-(old[0] if old else 0)
                if count>self.DETAIL_MAX_TILES or size>self.DETAIL_MAX_BYTES:
                    # Drop the least recently used 2 % in one pass.
                    for row in db.execute('SELECT key,length(data) FROM tiles ORDER BY touched LIMIT ?',(max(1,count//50),)).fetchall():
                        db.execute('DELETE FROM tiles WHERE key=?',(row[0],));count-=1;size-=row[1]
                self._detail_stats=(count,size)
        except (OSError,sqlite3.Error):pass

    def _cached(self,generation,z,x,y):
        """Generation-validated disk lookup, restricted to the small I/O pool."""
        disk=self.path.parent/(self.path.stem+'-tiles')/generation/str(z)/str(x)/f'{y}.mvt.gz'
        with self.connect() as db:
            db.execute('BEGIN')
            meta=dict(db.execute('SELECT key,value FROM metadata'))
            if meta.get('complete')!='true':raise HTTPException(503,'Vektoru dati vēl nav sagatavoti.')
            if self.generation(meta.get('generation',''))!=generation:raise HTTPException(404,'Datu versija ir mainījusies.')
            with self.lock:
                key=(generation,z,x,y)
                data=self.cache.get(key)
                if data is not None:
                    self.cache.move_to_end(key)
                    return data
            if disk.is_file():return disk.read_bytes()
            return self.detail_get(f'{generation}/{z}/{x}/{y}') if z>10 else None

    def _generate(self,generation,z,x,y):
        disk=self.path.parent/(self.path.stem+'-tiles')/generation/str(z)/str(x)/f'{y}.mvt.gz'
        with self.connect() as db:
            db.execute('BEGIN')
            meta=dict(db.execute('SELECT key,value FROM metadata'))
            if meta.get('complete')!='true':raise HTTPException(503,'Vektoru dati vēl nav sagatavoti.')
            if self.generation(meta.get('generation',''))!=generation:raise HTTPException(404,'Datu versija ir mainījusies.')
            if disk.is_file():return disk.read_bytes()
            key=f'{generation}/{z}/{x}/{y}'
            if z>10:
                cached=self.detail_get(key)
                if cached is not None:return cached
            data=self.encode(db,z,x,y)
            # National overview files are finite; arbitrary detail persists in a
            # bounded LRU SQLite cache so process restarts keep visited places.
            if z<=10:
                temp=None
                try:
                    disk.parent.mkdir(parents=True,exist_ok=True)
                    with tempfile.NamedTemporaryFile(dir=disk.parent,delete=False) as handle:
                        temp=Path(handle.name);handle.write(data)
                    temp.replace(disk)
                except OSError:pass
                finally:
                    if temp is not None:temp.unlink(missing_ok=True)
            else:self.detail_put(key,data)
            return data

    def _future(self,generation,z,x,y):
        from concurrent.futures import Future
        tile_bounds(z,x,y,self.maxzoom)
        if not re.fullmatch(r'[a-f0-9]{16}',generation):raise HTTPException(404,'Nezināma datu versija.')
        bounds=tile_bounds(z,x,y,self.maxzoom)
        if bounds[2]<2300000 or bounds[0]>3200000 or bounds[3]<7400000 or bounds[1]>8050000:
            result=Future();result.set_result(gzip.compress(mapbox_vector_tile.encode([
                {'name':kind,'features':[]} for kind in self.layer_names]),mtime=0));return result
        key=(generation,z,x,y)
        with self.lock:
            if key in self.flights:return self.flights[key]
            if len(self.flights)>=self.MAX_FLIGHTS:raise HTTPException(503,'Karte ir noslogota.')
            future=Future()
            self.flights[key]=future
        def completed(result):
            try:
                data=result.result()
                with self.lock:
                    self.cache[key]=data;self.cache.move_to_end(key)
                    self.cache_bytes=getattr(self,'cache_bytes',0)+len(data)
                    while len(self.cache)>8192 or self.cache_bytes>96*1024*1024:
                        self.cache_bytes-=len(self.cache.popitem(last=False)[1])
            except Exception:
                pass  # The awaited future retains the failure for its callers.
            finally:
                with self.lock:self.flights.pop(key,None)
        future.add_done_callback(completed)
        def encoded(result):
            with self.lock:self.encoding-=1
            try:
                data=result.result()
                if not future.done():future.set_result(data)
            except Exception as error:
                if not future.done():future.set_exception(error)
        def looked_up(result):
            try:
                data=result.result()
                if data is not None:
                    if not future.done():future.set_result(data)
                    return
                with self.lock:
                    if self.encoding>=self.MAX_ENCODING:raise HTTPException(503,'Karte ir noslogota.')
                    self.encoding+=1
                try:
                    generated=self.pool.submit(self._generate,generation,z,x,y)
                except Exception:
                    with self.lock:self.encoding-=1
                    raise
                generated.add_done_callback(encoded)
            except Exception as error:
                if not future.done():future.set_exception(error)
        try:
            _READ_POOL.submit(self._cached,generation,z,x,y).add_done_callback(looked_up)
        except Exception as error:
            future.set_exception(error)
        return future

    def tile(self,generation,z,x,y):
        return self._future(generation,z,x,y).result(timeout=90)

    async def tile_response(self,generation,z,x,y):
        started=time.perf_counter()
        future=self._future(generation,z,x,y)
        data=await asyncio.wait_for(asyncio.shield(asyncio.wrap_future(future)),90)
        return Response(data,media_type='application/vnd.mapbox-vector-tile',headers={
            'Content-Encoding':'gzip','Cache-Control':'public, max-age=86400, immutable',
            'ETag':f'"{generation}-{z}-{x}-{y}"',
            'Server-Timing':f'vector;dur={(time.perf_counter()-started)*1000:.2f}'})
