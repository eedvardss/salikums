"""Map routes for prepared GEO RĪGA 3D open data (LOD2/LOD1 buildings, DTM).

Everything is read from SQLite files that ``atlas.maps.georiga.import_3d`` publishes
atomically under ``.runtime/georiga-3d``; requests never reach the sources. A
missing product is reported as unavailable in the manifest, and its tiles are
empty, so the map degrades to the generic basemap where nothing was imported.
"""

import gzip
import json
import math
import os
import re
import zlib
from functools import lru_cache

import mapbox_vector_tile
import numpy as np
import shapely
from fastapi import APIRouter, HTTPException, Query, Response
from shapely.geometry import Point

from ..cache import READ_ONLY
from ..tiles import blank_png, valid_tile
from ..vector.store import VectorStore
from . import models_3d as g

router = APIRouter(prefix="/api/v1/map/georiga-3d")
PREFIX = "/api/v1/map/georiga-3d"
LOD1_LAYER = "georigaLod1"
lod1_store = VectorStore(
    g.LOD1_PATH, (LOD1_LAYER,), f"{PREFIX}/lod1", maxzoom=16, tight_bounds=True
)
IMMUTABLE = "public, max-age=31536000, immutable"
# Hillshade and contour URLs carry no data version so the static map catalogue
# can name them; a day of caching is a fair trade for an irregularly updated source.
DAILY = "public, max-age=86400"
HIT_RADIUS = 1.5  # metres around a picked surface point


def _identity(path):
    try:
        stat = os.stat(path)
    except OSError:
        return None
    return stat.st_ino, stat.st_mtime_ns, stat.st_size


@lru_cache(maxsize=8)
def _metadata_for(path, identity):
    with READ_ONLY.connect(path, timeout=2) as db:
        metadata = dict(db.execute("SELECT key, value FROM metadata"))
    return metadata if metadata.get("complete") == "true" else None


def metadata(path):
    identity = _identity(path)
    if identity is None:
        return None
    try:
        return _metadata_for(str(path), identity)
    except Exception:  # noqa: BLE001 - optional local data is reported as unavailable
        return None


def _json(value, default=None):
    try:
        return json.loads(value) if value is not None else default
    except ValueError:
        return default


def lod2_manifest():
    meta = metadata(g.LOD2_PATH)
    if not meta:
        return {"available": False}
    generation = meta["generation"]
    return {
        "available": True,
        "generation": generation,
        "tileset": f"{PREFIX}/lod2/{generation}/tileset.json",
        "bounds": _json(meta.get("bounds")),
        "coverage": _json(meta.get("coverage"), []),
        "buildings": int(meta.get("buildings", 0)),
        "areas": len(_json(meta.get("areas"), [])),
        "completeCity": meta.get("complete_city") == "true",
        "sourceUrl": g.PAGES["lod2"],
        "sourceModified": meta.get("source_modified") or None,
        "prepared": meta.get("created"),
    }


def lod1_manifest():
    try:
        manifest = lod1_store.manifest()
    except Exception:  # noqa: BLE001 - optional local data is reported as unavailable
        return {"available": False}
    if not manifest.get("available"):
        return {"available": False}
    layer = next((item for item in manifest["layers"] if item.get("id") == LOD1_LAYER), {})
    return {
        "available": True,
        "generation": manifest["generation"],
        "tiles": manifest["tiles"],
        "sourceLayer": LOD1_LAYER,
        "minzoom": 13,
        "maxzoom": 16,
        "bounds": manifest["bounds"],
        "coverage": layer.get("coverage", []),
        "buildings": layer.get("featureCount"),
        "sourceUrl": g.PAGES["lod1"],
        "sourceModified": layer.get("sourceModified"),
        "prepared": layer.get("fetchedAt"),
    }


def dtm_manifest():
    meta = metadata(g.DTM_PATH)
    if not meta:
        return {"available": False}
    products = _json(meta.get("products"), {})
    sheets = _json(meta.get("sheets"), [])
    return {
        "available": True,
        "generation": meta["generation"],
        "bounds": _json(meta.get("bounds")),
        "elevation": _json(meta.get("elevation")),
        "sheets": len(sheets),
        "step": float(meta.get("step", 1)),
        "hillshade": {
            "tiles": [f"{PREFIX}/dtm/hillshade/{{z}}/{{x}}/{{y}}.webp"],
            "minzoom": 12,
            "maxzoom": 16,
            "count": products.get("hillshade", {}).get("tiles"),
        },
        "contours": {
            "tiles": [f"{PREFIX}/dtm/contours/{{z}}/{{x}}/{{y}}.mvt"],
            "minzoom": 13,
            "maxzoom": 16,
            "intervals": _json(meta.get("contourIntervals"), {}),
        },
        "heightSystem": "LAS-2000.5",
        "captured": "2022-08",
        "sourceUrl": g.PAGES["dtm"],
        "sourceModified": max((s.get("modified") or "" for s in sheets), default=None) or None,
        "prepared": meta.get("created"),
    }


@router.get("/manifest")
def manifest():
    return Response(
        json.dumps(
            {
                "attribution": g.ATTRIBUTION,
                "license": g.LICENSE,
                "lod2": lod2_manifest(),
                "lod1": lod1_manifest(),
                "dtm": dtm_manifest(),
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        media_type="application/json",
        headers={"Cache-Control": "no-cache"},
    )


# ---------------------------------------------------------------- LOD2


def _lod2_current(generation):
    meta = metadata(g.LOD2_PATH)
    if not meta or meta["generation"] != generation:
        raise HTTPException(404, "3D ēku datu versija ir mainījusies.")
    return meta


@lru_cache(maxsize=2)
def _tileset_gzip(generation, tileset):
    return gzip.compress(tileset.encode(), compresslevel=6, mtime=0)


@router.get("/lod2/{generation}/tileset.json")
def lod2_tileset(generation: str):
    meta = _lod2_current(generation)
    return Response(
        _tileset_gzip(generation, meta["tileset"]),
        media_type="application/json",
        headers={"Content-Encoding": "gzip", "Cache-Control": IMMUTABLE, "Vary": "Accept-Encoding"},
    )


@router.get("/lod2/{generation}/{kind}/{key}.b3dm")
def lod2_tile(generation: str, kind: str, key: str):
    if kind not in ("cells", "blocks") or not re.fullmatch(r"-?\d{1,6}_-?\d{1,6}", key):
        raise HTTPException(404)
    _lod2_current(generation)
    with READ_ONLY.connect(g.LOD2_PATH, timeout=2) as db:
        row = db.execute(
            "SELECT data FROM tiles WHERE path = ?", (f"{kind}/{key}.b3dm",)
        ).fetchone()
    if row is None:
        raise HTTPException(404)
    return Response(
        row[0],
        media_type="application/octet-stream",
        headers={
            "Content-Encoding": "gzip",
            "Cache-Control": IMMUTABLE,
            "Vary": "Accept-Encoding",
            "X-Content-Type-Options": "nosniff",
        },
    )


def building_at(lng, lat):
    """The LOD2 building whose footprint holds (or nearly touches) a point."""
    meta = metadata(g.LOD2_PATH)
    if not meta:
        return None
    easting, northing = g.FROM_WGS.transform(lng, lat)
    point = Point(easting, northing)
    radius = HIT_RADIUS
    with READ_ONLY.connect(g.LOD2_PATH, timeout=2) as db:
        rows = db.execute(
            "SELECT b.id, b.area, b.objectid, b.base, b.top, b.roof, b.footprint_area, b.footprint, a.label, a.source "
            "FROM spatial s JOIN buildings b ON b.id = s.id JOIN areas a ON a.id = b.area "
            "WHERE s.minx <= ? AND s.maxx >= ? AND s.miny <= ? AND s.maxy >= ? LIMIT 200",
            (easting + radius, easting - radius, northing + radius, northing - radius),
        ).fetchall()
    best = None
    for row in rows:
        distance = shapely.from_wkb(row[7]).distance(point)
        if distance > radius:
            continue
        rank = (distance > 0, distance, row[6])
        if best is None or rank < best[0]:
            best = (rank, row)
    if best is None:
        return None
    _, (building_id, area, objectid, base, top, roof, footprint_area, _, label, source) = best
    source = _json(source, {})
    return {
        "id": f"{area}-{objectid}" if objectid is not None else f"{area}-n{building_id}",
        "area": label,
        "objectId": objectid,
        "height": round(top - base, 1),
        "roofMean": round(roof - base, 1),
        "top": round(top, 1),
        "base": round(base, 1),
        "footprintArea": round(footprint_area),
        "source": {
            "label": "Rīgas apkaimju LOD2 modeļi",
            "url": g.PAGES["lod2"],
            "file": source.get("file"),
            "modified": source.get("modified"),
        },
    }


@router.get("/lod2/building")
def lod2_building(
    lng: float = Query(ge=20, le=29),
    lat: float = Query(ge=55, le=59),
):
    found = building_at(lng, lat)
    if found is None:
        raise HTTPException(404, "Šajā vietā LOD2 ēkas nav.")
    return found


# ---------------------------------------------------------------- LOD1


@router.get("/lod1/{generation}/{z}/{x}/{y}.mvt")
async def lod1_tile(generation: str, z: int, x: int, y: int):
    if not valid_tile(z, x, y, 4, 16):
        raise HTTPException(400, "Nederīga kartes koordināta.")
    return await lod1_store.tile_response(generation, z, x, y)


# ---------------------------------------------------------------- DTM


@lru_cache(maxsize=1)
def _empty_contours():
    return gzip.compress(mapbox_vector_tile.encode([{"name": "contours", "features": []}]), mtime=0)


def _dtm_tile(table, z, x, y):
    meta = metadata(g.DTM_PATH)
    if not meta:
        return None, None
    with READ_ONLY.connect(g.DTM_PATH, timeout=2) as db:
        row = db.execute(
            f"SELECT data FROM {table} WHERE z = ? AND x = ? AND y = ?", (z, x, y)
        ).fetchone()
    return (row[0] if row else None), meta["generation"]


@router.get("/dtm/hillshade/{z}/{x}/{y}.webp")
def dtm_hillshade(z: int, x: int, y: int):
    if not valid_tile(z, x, y, 0, 22):
        raise HTTPException(400, "Nederīga kartes koordināta.")
    data, generation = _dtm_tile("hillshade", z, x, y) if 12 <= z <= 16 else (None, None)
    headers = {"Cache-Control": DAILY, "X-Content-Type-Options": "nosniff"}
    if data is None:
        # Transparent outside coverage: the map shows no tile error.
        return Response(blank_png(), media_type="image/png", headers=headers)
    return Response(
        data, media_type="image/webp", headers={**headers, "ETag": f'"{generation}-{z}-{x}-{y}"'}
    )


@router.get("/dtm/contours/{z}/{x}/{y}.mvt")
def dtm_contours(z: int, x: int, y: int):
    if not valid_tile(z, x, y, 0, 22):
        raise HTTPException(400, "Nederīga kartes koordināta.")
    data, generation = _dtm_tile("contours", z, x, y) if 13 <= z <= 16 else (None, None)
    headers = {
        "Content-Encoding": "gzip",
        "Cache-Control": DAILY,
        "Vary": "Accept-Encoding",
    }
    if generation:
        headers["ETag"] = f'"{generation}-{z}-{x}-{y}"'
    return Response(
        data or _empty_contours(), media_type="application/vnd.mapbox-vector-tile", headers=headers
    )


@lru_cache(maxsize=64)
def _grid_chunk(identity, col, row, chunk):
    with READ_ONLY.connect(g.DTM_PATH, timeout=2) as db:
        found = db.execute("SELECT data FROM grid WHERE col = ? AND row = ?", (col, row)).fetchone()
    if found is None:
        return None
    values = np.frombuffer(zlib.decompress(found[0]), dtype="<i2")
    # The importer stores only whole, chunk-aligned chunk x chunk blocks. Any other
    # size has an unknown shape; never guess one (a 250x10 block is also 50x50).
    if values.size != chunk * chunk:
        return None
    return values.reshape(chunk, chunk)


def elevation_at(lng, lat):
    meta = metadata(g.DTM_PATH)
    if not meta:
        return None
    step, west, north = float(meta["step"]), float(meta["west"]), float(meta["north"])
    chunk = int(meta.get("chunk", 250))
    easting, northing = g.FROM_WGS.transform(lng, lat)
    col, row = math.floor((easting - west) / step), math.floor((north - northing) / step)
    if col < 0 or row < 0:
        return None
    data = _grid_chunk(_identity(g.DTM_PATH), col // chunk, row // chunk, chunk)
    if data is None:
        return None
    value = int(data[row % chunk, col % chunk])
    if value == -32768:
        return None
    return {
        "elevation": round(value / 100, 2),
        "heightSystem": "LAS-2000.5",
        "captured": "2022-08",
        "grid": step,
        "source": {"label": "Digitālais reljefa modelis (DTM)", "url": g.PAGES["dtm"]},
    }


@router.get("/dtm/elevation")
def dtm_elevation(
    lng: float = Query(ge=20, le=29),
    lat: float = Query(ge=55, le=59),
):
    found = elevation_at(lng, lat)
    if found is None:
        raise HTTPException(404, "Šajā vietā reljefa modeļa nav.")
    return found
