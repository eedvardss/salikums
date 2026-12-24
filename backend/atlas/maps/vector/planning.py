"""Local complete TAPIS geometries. Rendering and inspection never call WFS/WMS."""

import json
import re

from fastapi import APIRouter, HTTPException, Response
from pyproj import Transformer
from shapely import from_wkb, to_geojson
from shapely.ops import transform

from .import_planning import CATALOG, LAYERS, ROOT, layer_store

router = APIRouter(prefix="/api/v1/map/planning/vector", tags=["map"])
_STORES = {}
_TO_WGS84 = Transformer.from_crs(3857, 4326, always_xy=True).transform


def store(kind):
    if kind not in LAYERS:
        raise HTTPException(404, "Nezināms plānojuma slānis.")
    key = (kind, str(ROOT))
    if key not in _STORES:
        _STORES[key] = layer_store(kind, ROOT)
    return _STORES[key]


def manifest():
    layers = {}
    for kind in LAYERS:
        current = store(kind).manifest()
        detail = next((layer for layer in current.get("layers", []) if layer.get("id") == kind), {})
        ready = False
        if current.get("complete"):
            try:
                prepared = json.loads((ROOT / f"{kind}.ready.json").read_text())
                ready = (
                    prepared.get("generation") == current["generation"]
                    and prepared.get("complete") is True
                )
            except (OSError, ValueError, KeyError):
                pass
        layers[kind] = {
            **detail,
            "available": ready,
            "complete": current.get("complete", False),
            "overviewPrepared": ready,
            "geometryType": "polygon",
            "sourceLayer": kind,
            "sourceUrl": CATALOG,
            "attribution": "TAPIS / ĢeoLatvija · CC0",
        }
    return {"layers": layers}


@router.get("/manifest")
def get_manifest(response: Response):
    response.headers["Cache-Control"] = "no-cache"
    return manifest()


@router.get("/{kind}/{generation}/{z}/{x}/{y}.mvt")
async def get_tile(kind: str, generation: str, z: int, x: int, y: int):
    return await store(kind).tile_response(generation, z, x, y)


@router.get("/object/{kind}/{source_id}")
def get_object(kind: str, source_id: str):
    if not re.fullmatch(r"[A-Za-z0-9_]+\.[0-9]+", source_id):
        raise HTTPException(400, "Nederīgs avota objekta identifikators.")
    with store(kind).connect() as db:
        row = db.execute(
            "SELECT geometry,properties FROM features WHERE kind=? AND source_id=?",
            (kind, source_id),
        ).fetchone()
    if row is None:
        raise HTTPException(404, "Objekts nav atrasts vietējā datu kopā.")
    geometry = transform(_TO_WGS84, from_wkb(row[0]))
    return {
        "type": "Feature",
        "id": source_id,
        "geometry": json.loads(to_geojson(geometry)),
        "properties": {
            **json.loads(row[1]),
            "source_id": source_id,
            "sourceUrl": CATALOG,
            "licence": "CC0-1.0",
        },
    }
