"""Local, indexed official VZD geometry. No network request on the tile path."""

import asyncio
import gzip
import hashlib
import json
import os
import re
import time
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from pathlib import Path

import mapbox_vector_tile
from fastapi import APIRouter, HTTPException, Response
from pyproj import Transformer
from shapely import from_wkb, make_valid, to_geojson
from shapely.errors import GEOSException
from shapely.geometry import box
from shapely.ops import transform, unary_union

from ...core.paths import RUNTIME
from ..cache import READ_ONLY, ByteLRU, write_atomic
from ..tiles import LATVIA_LNGLAT, checked_tile_bounds
from .store import gzip_tile, tile_response
from .tile_delivery import TileDelivery

router = APIRouter(prefix="/api/v1/map/cadastre/vector", tags=["map"])
DB_PATH = Path(os.environ.get("ATLAS_CADASTRE_VECTOR_DB", RUNTIME / "cadastre.sqlite"))
_RENDER_VERSION = "2"
_DELIVERY = TileDelivery(
    ThreadPoolExecutor(max_workers=4, thread_name_prefix="cadastre-encode"),
    ByteLRU(4096, 160 * 1024 * 1024),
)
TO_WGS84 = Transformer.from_crs(3857, 4326, always_xy=True).transform
_LATVIA = box(*Transformer.from_crs(4326, 3857, always_xy=True).transform_bounds(*LATVIA_LNGLAT))
_EMPTY_TILE = gzip.compress(
    mapbox_vector_tile.encode(
        [{"name": "parcels", "features": []}, {"name": "buildings", "features": []}]
    ),
    mtime=0,
)
_OBJECT_REFERENCE_DIGITS = {"parcels": 11, "buildings": 14}


def public_generation(snapshot):
    return hashlib.sha256(f"{snapshot}:{_RENDER_VERSION}".encode()).hexdigest()[:16]


@contextmanager
def connect():
    if not DB_PATH.is_file():
        raise HTTPException(503, "Vietējie kadastra dati vēl nav importēti.")
    with READ_ONLY.connect(DB_PATH, timeout=5) as db:
        yield db


def manifest():
    if not DB_PATH.is_file():
        return {"available": False, "complete": False}
    with connect() as db:
        meta = dict(db.execute("SELECT key,value FROM metadata"))
        regions = [json.loads(r[0]) for r in db.execute("SELECT value FROM regions ORDER BY code")]
    generation = public_generation(meta.get("generation", "pending"))
    return {
        "available": bool(regions),
        "complete": meta.get("complete") == "true",
        "generation": generation,
        "regions": regions,
        "minzoom": 4,
        "maxzoom": 16,
        "bounds": list(LATVIA_LNGLAT),
        "tiles": [f"/api/v1/map/cadastre/vector/{generation}/{{z}}/{{x}}/{{y}}.mvt"],
        "attribution": "Valsts zemes dienests · CC BY 4.0",
        "sourceUrl": "https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atverti-telpiskie-dati",
    }


@router.get("/manifest")
def get_manifest(response: Response):
    response.headers["Cache-Control"] = "no-cache"
    return manifest()


def tile_bounds(z, x, y):
    return checked_tile_bounds(z, x, y, 4, 16)


def polygonal_parts(geom):
    """Keep polygon portions when clipping also yields boundary-only contacts."""
    if geom.geom_type in ("Polygon", "MultiPolygon"):
        return geom
    if geom.geom_type == "GeometryCollection":
        pieces = [polygonal_parts(part) for part in geom.geoms]
        pieces = [part for part in pieces if part is not None and not part.is_empty]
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
    bounds = tile_bounds(z, x, y)
    pixel = (bounds[2] - bounds[0]) / 4096
    # A two-screen-pixel area cutoff at overview scales avoids rendering invisible
    # geometry; exact geometry and all objects remain available at detail scales.
    threshold = ((bounds[2] - bounds[0]) / 256) ** 2 * 2 if z < 13 else 0
    clip = box(*bounds).buffer(pixel * 8)
    layers = {"parcels": [], "buildings": []}
    with connect() if connection is None else nullcontext(connection) as db:
        # At national zoom the area index skips subpixel objects before reading
        # their geometry pages; at street zoom the spatial index is selective.
        join = "FROM features f JOIN spatial s"
        if (
            z < 10
            and db.execute("SELECT 1 FROM sqlite_master WHERE name='feature_area'").fetchone()
        ):
            join = "FROM features f INDEXED BY feature_area CROSS JOIN spatial s"
        sql = (
            f"SELECT f.id,f.kind,f.reference,CASE WHEN ? THEN f.overview ELSE f.geometry END {join} "
            "ON s.id=f.id WHERE s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=? AND f.area>=?"
        )
        west, south, east, north = clip.bounds
        for fid, kind, reference, raw in db.execute(
            sql, (z < 12, east, west, north, south, threshold)
        ):
            if kind == "buildings" and z < 12:
                continue
            geom = clip_polygonal(from_wkb(raw), clip)
            if geom is None or geom.is_empty:
                continue
            geom = geom.simplify(pixel * 0.6, preserve_topology=True)
            layers[kind].append(
                {
                    "id": fid,
                    "geometry": geom,
                    "properties": {"cadastral_reference": reference, "kind": kind},
                }
            )
    return gzip_tile(layers, bounds, extent=4096)


def _validated(db, generation):
    db.execute("BEGIN")
    metadata = dict(db.execute("SELECT key,value FROM metadata"))
    if public_generation(metadata.get("generation", "")) != generation:
        raise HTTPException(404, "Datu versija ir mainījusies.")
    if metadata.get("complete") != "true":
        raise HTTPException(503, "Vietējie kadastra dati vēl tiek importēti.")


def tile_path(generation, z, x, y):
    return DB_PATH.parent / "cadastre-tiles" / generation / str(z) / str(x) / f"{y}.pbf.gz"


def _cached(generation, z, x, y):
    # Validate both memory and disk hits against one current read snapshot.
    # Cache reads never wait for the CPU-bound encoder queue.
    with connect() as db:
        _validated(db, generation)
        data = _DELIVERY.remembered((str(DB_PATH), generation, z, x, y))
        if data is not None:
            return data
        disk = tile_path(generation, z, x, y)
        if disk.is_file():
            return disk.read_bytes()
    return None


def _generate(generation, z, x, y):
    with connect() as db:
        _validated(db, generation)
        data = encode_tile(z, x, y, connection=db)
    write_atomic(tile_path(generation, z, x, y), data)
    return data


def _tile_future(generation, z, x, y):
    bounds = tile_bounds(z, x, y)
    if not re.fullmatch(r"[a-f0-9]{16}", generation):
        raise HTTPException(404, "Nezināma datu versija.")
    if not _LATVIA.intersects(box(*bounds)):
        future = Future()
        future.set_result(_EMPTY_TILE)
        return future
    return _DELIVERY.deliver(
        (str(DB_PATH), generation, z, x, y),
        lambda: _cached(generation, z, x, y),
        lambda: _generate(generation, z, x, y),
    )


def get_tile(generation: str, z: int, x: int, y: int):
    """Synchronous CLI/test entry point; HTTP uses the nonblocking handler below."""
    started = time.perf_counter()
    return tile_response(
        _tile_future(generation, z, x, y).result(timeout=90), generation, z, x, y, started
    )


@router.get("/{generation}/{z}/{x}/{y}.mvt")
async def get_tile_async(generation: str, z: int, x: int, y: int):
    started = time.perf_counter()
    data = await asyncio.wait_for(
        asyncio.shield(asyncio.wrap_future(_tile_future(generation, z, x, y))), 90
    )
    return tile_response(data, generation, z, x, y, started)


@router.get("/object/{kind}/{reference}")
def get_object(kind: str, reference: str):
    expected = _OBJECT_REFERENCE_DIGITS.get(kind)
    if expected is None or not re.fullmatch(rf"\d{{{expected}}}", reference):
        raise HTTPException(400, "Nederīgs kadastra apzīmējums.")
    with connect() as db:
        rows = db.execute(
            "SELECT geometry,properties FROM features WHERE kind=? AND reference=?",
            (kind, reference),
        ).fetchall()
    if not rows:
        raise HTTPException(404, "Objekts nav atrasts vietējā datu kopā.")
    geom = transform(TO_WGS84, unary_union([from_wkb(row[0]) for row in rows]))
    properties = {
        **json.loads(rows[0][1]),
        "cadastral_reference": reference,
        "kind": kind,
        "source": "VZD",
        "licence": "CC BY 4.0",
    }
    # Alias only verified source meanings. CODE is a cadastral reference, not a
    # building name or fabricated INSPIRE id; GEOM_ACT_D is not lifespan version.
    properties["nationalcadastralreference"] = reference
    if "area_m2" in properties:
        properties["areavalue"] = properties["area_m2"]
        properties["areavalue_uom"] = "m2"
    return {"type": "Feature", "geometry": json.loads(to_geojson(geom)), "properties": properties}
