"""Local, indexed official VZD geometry. No network request on the tile path."""
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
import asyncio
import time
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import sqlite3
import threading

from fastapi import APIRouter, HTTPException, Response
import mapbox_vector_tile
from pyproj import Transformer
from shapely import from_wkb, to_geojson, make_valid
from shapely.errors import GEOSException
from shapely.geometry import box
from shapely.ops import transform, unary_union

router = APIRouter(prefix="/api/v1/map/cadastre/vector", tags=["map"])
DB_PATH = Path(os.environ.get("ATLAS_CADASTRE_VECTOR_DB", Path(__file__).resolve().parents[2] / ".runtime/cadastre.sqlite"))
HALF_WORLD = 20037508.342789244
_CACHE = OrderedDict()
_LOCK = threading.Lock()
_FLIGHTS = {}
_READ_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="cadastre-read")
_ENCODE_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="cadastre-encode")
_ENCODING = 0
_MAX_CACHE = 160 * 1024 * 1024
_RENDER_VERSION = "2"


def public_generation(snapshot):
    return hashlib.sha256(f"{snapshot}:{_RENDER_VERSION}".encode()).hexdigest()[:16]
_TO_WGS84 = Transformer.from_crs(3857, 4326, always_xy=True).transform
_LATVIA = box(*Transformer.from_crs(4326,3857,always_xy=True).transform_bounds(20.9,55.6,28.3,58.15))
_EMPTY_TILE = gzip.compress(mapbox_vector_tile.encode([
    {"name":"parcels","features":[]},{"name":"buildings","features":[]}]),mtime=0)


@contextmanager
def connect():
    if not DB_PATH.is_file():
        raise HTTPException(503, "Vietējie kadastra dati vēl nav importēti.")
    db = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=5)
    db.execute("PRAGMA query_only=ON")
    try:
        yield db
    finally:
        db.close()


def manifest():
    if not DB_PATH.is_file():
        return {"available": False, "complete": False}
    with connect() as db:
        meta = dict(db.execute("SELECT key,value FROM metadata"))
        regions = [json.loads(r[0]) for r in db.execute("SELECT value FROM regions ORDER BY code")]
    generation = public_generation(meta.get("generation", "pending"))
    return {"available": bool(regions), "complete": meta.get("complete") == "true",
            "generation": generation, "regions": regions, "minzoom": 4, "maxzoom": 16,
            "bounds": [20.9,55.6,28.3,58.15],
            "tiles": [f"/api/v1/map/cadastre/vector/{generation}/{{z}}/{{x}}/{{y}}.mvt"],
            "attribution": "Valsts zemes dienests · CC BY 4.0",
            "sourceUrl": "https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atverti-telpiskie-dati"}


@router.get("/manifest")
def get_manifest(response: Response):
    response.headers["Cache-Control"] = "no-cache"
    return manifest()


def tile_bounds(z, x, y):
    if not 4 <= z <= 16 or not 0 <= x < 2**z or not 0 <= y < 2**z:
        raise HTTPException(400, "Nederīga kartes koordināta.")
    width = 2 * HALF_WORLD / 2**z
    west = -HALF_WORLD + x * width
    north = HALF_WORLD - y * width
    return west, north-width, west+width, north


def polygonal_parts(geom):
    """Keep polygon portions when clipping also yields boundary-only contacts."""
    if geom.geom_type in ("Polygon","MultiPolygon"):
        return geom
    if geom.geom_type == "GeometryCollection":
        pieces=[polygonal_parts(part) for part in geom.geoms]
        pieces=[part for part in pieces if part is not None and not part.is_empty]
        return unary_union(pieces) if pieces else None
    return None


def clip_polygonal(geom, clip):
    try:
        clipped = geom.intersection(clip)
    except GEOSException:
        # Projection can expose near-coincident source edges. Repair the local
        # rendering copy and retain its polygon portions, not a missing tile.
        clipped = make_valid(geom).intersection(clip)
    return polygonal_parts(clipped)


def encode_tile(z, x, y, connection=None):
    bounds = tile_bounds(z,x,y)
    pixel = (bounds[2]-bounds[0])/4096
    # A two-screen-pixel area cutoff at overview scales avoids rendering invisible
    # geometry; exact geometry and all objects remain available at detail scales.
    threshold = ((bounds[2]-bounds[0])/256)**2 * 2 if z < 13 else 0
    clip = box(*bounds).buffer(pixel * 8)
    sql = """SELECT f.id,f.kind,f.reference,CASE WHEN ? THEN f.overview ELSE f.geometry END FROM features f
        JOIN spatial s ON s.id=f.id WHERE s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=?
        AND f.area>=?"""
    layers = {"parcels": [], "buildings": []}
    with (connect() if connection is None else nullcontext(connection)) as db:
        # At national zoom the area index skips subpixel objects before reading
        # their geometry pages; at street zoom the spatial index is selective.
        if z < 10 and db.execute("SELECT 1 FROM sqlite_master WHERE name='feature_area'").fetchone():
            sql = sql.replace("FROM features f\n        JOIN spatial", "FROM features f INDEXED BY feature_area\n        CROSS JOIN spatial")
        for fid,kind,reference,raw in db.execute(sql,(z < 12,clip.bounds[2],clip.bounds[0],clip.bounds[3],clip.bounds[1],threshold)):
            if kind == "buildings" and z < 12:
                continue
            geom = from_wkb(raw)
            geom = clip_polygonal(geom,clip)
            if geom is None or geom.is_empty:
                continue
            geom = geom.simplify(pixel * .6, preserve_topology=True)
            layers[kind].append({"id": fid,"geometry": geom,"properties":{"cadastral_reference": reference,"kind":kind}})
    return gzip.compress(mapbox_vector_tile.encode([{"name":k,"features":v} for k,v in layers.items()],
        default_options={"quantize_bounds":bounds,"extents":4096}), compresslevel=3, mtime=0)


def _validated(db,generation):
    db.execute("BEGIN")
    metadata=dict(db.execute("SELECT key,value FROM metadata"))
    if public_generation(metadata.get("generation",""))!=generation:
        raise HTTPException(404,"Datu versija ir mainījusies.")
    if metadata.get("complete")!="true":
        raise HTTPException(503,"Vietējie kadastra dati vēl tiek importēti.")


def tile_path(generation,z,x,y):
    return DB_PATH.parent/"cadastre-tiles"/generation/str(z)/str(x)/f"{y}.pbf.gz"


def _cached(generation,z,x,y):
    # Validate both memory and disk hits against one current read snapshot.
    # Cache reads never wait for the CPU-bound encoder queue.
    with connect() as db:
        _validated(db,generation)
        key=(str(DB_PATH),generation,z,x,y)
        with _LOCK:
            data=_CACHE.get(key)
            if data is not None:_CACHE.move_to_end(key)
        if data is not None:return data
        disk=tile_path(generation,z,x,y)
        if disk.is_file():return disk.read_bytes()
    return None


def _generate(generation,z,x,y):
    with connect() as db:
        _validated(db,generation)
        data=encode_tile(z,x,y,connection=db)
    disk=tile_path(generation,z,x,y)
    disk.parent.mkdir(parents=True,exist_ok=True)
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=disk.parent,delete=False) as handle:
            temp=Path(handle.name);handle.write(data)
        temp.replace(disk)
    finally:
        if temp is not None:temp.unlink(missing_ok=True)
    return data


def _tile_future(generation,z,x,y):
    global _ENCODING
    bounds=tile_bounds(z,x,y)
    if not re.fullmatch(r"[a-f0-9]{16}",generation):
        raise HTTPException(404,"Nezināma datu versija.")
    if not _LATVIA.intersects(box(*bounds)):
        future=Future();future.set_result(_EMPTY_TILE);return future
    key=(str(DB_PATH),generation,z,x,y)
    with _LOCK:
        if key in _FLIGHTS:return _FLIGHTS[key]
        if len(_FLIGHTS)>=4096:raise HTTPException(503,"Karte ir noslogota.")
        future=Future();_FLIGHTS[key]=future
    def completed(result):
        try:
            data=result.result()
            with _LOCK:
                _CACHE[key]=data;_CACHE.move_to_end(key)
                while len(_CACHE)>4096 or sum(map(len,_CACHE.values()))>_MAX_CACHE:
                    _CACHE.popitem(last=False)
        except Exception:pass
        finally:
            with _LOCK:_FLIGHTS.pop(key,None)
    future.add_done_callback(completed)
    def encoded(result):
        global _ENCODING
        with _LOCK:_ENCODING-=1
        try:future.set_result(result.result())
        except Exception as error:future.set_exception(error)
    def looked_up(result):
        global _ENCODING
        try:
            data=result.result()
            if data is not None:
                future.set_result(data);return
            with _LOCK:
                if _ENCODING>=1024:raise HTTPException(503,"Karte ir noslogota.")
                _ENCODING+=1
            try:generated=_ENCODE_POOL.submit(_generate,generation,z,x,y)
            except Exception:
                with _LOCK:_ENCODING-=1
                raise
            generated.add_done_callback(encoded)
        except Exception as error:future.set_exception(error)
    try:_READ_POOL.submit(_cached,generation,z,x,y).add_done_callback(looked_up)
    except Exception as error:future.set_exception(error)
    return future


def _response(data,generation,z,x,y,started):
    return Response(data,media_type="application/vnd.mapbox-vector-tile",headers={
        "Content-Encoding":"gzip","Cache-Control":"public, max-age=86400, immutable",
        "ETag":f'"{generation}-{z}-{x}-{y}"',
        "Server-Timing":f'vector;dur={(time.perf_counter()-started)*1000:.2f}'})


def get_tile(generation: str,z: int,x: int,y: int):
    """Synchronous CLI/test entry point; HTTP uses the nonblocking handler below."""
    started=time.perf_counter()
    return _response(_tile_future(generation,z,x,y).result(timeout=90),generation,z,x,y,started)


@router.get("/{generation}/{z}/{x}/{y}.mvt")
async def get_tile_async(generation: str,z: int,x: int,y: int):
    started=time.perf_counter()
    data=await asyncio.wait_for(asyncio.shield(asyncio.wrap_future(_tile_future(generation,z,x,y))),90)
    return _response(data,generation,z,x,y,started)


@router.get("/object/{kind}/{reference}")
def get_object(kind: str, reference: str):
    expected = {"parcels":11,"buildings":14}.get(kind)
    if expected is None or not re.fullmatch(rf"\d{{{expected}}}",reference):
        raise HTTPException(400,"Nederīgs kadastra apzīmējums.")
    with connect() as db:
        rows = db.execute("SELECT geometry,properties FROM features WHERE kind=? AND reference=?",(kind,reference)).fetchall()
    if not rows:
        raise HTTPException(404,"Objekts nav atrasts vietējā datu kopā.")
    geom = transform(_TO_WGS84, unary_union([from_wkb(row[0]) for row in rows]))
    properties = {**json.loads(rows[0][1]), "cadastral_reference":reference,
                  "kind":kind,"source":"VZD","licence":"CC BY 4.0"}
    # Alias only verified source meanings. CODE is a cadastral reference, not a
    # building name or fabricated INSPIRE id; GEOM_ACT_D is not lifespan version.
    properties["nationalcadastralreference"] = reference
    if "area_m2" in properties:
        properties["areavalue"] = properties["area_m2"]
        properties["areavalue_uom"] = "m2"
    return {"type":"Feature","geometry":json.loads(to_geojson(geom)),"properties":properties}
