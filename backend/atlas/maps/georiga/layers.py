"""Serve imported GEO RĪGA layers: manifest, vector tiles, point records and parcel facts.

Everything is read from the local snapshots written by ``atlas.maps.georiga.import_layers``;
no request reaches georiga.eu or data.gov.lv. Missing snapshots report
``available: false`` so the map and property panels degrade quietly.
"""

import json
import math
import re
import threading

from fastapi import APIRouter, HTTPException, Query, Response
from pyproj import Transformer
from shapely import from_wkb
from shapely.geometry import Point

from ..tiles import WORLD
from .catalog import ATTRIBUTION, CADASTRAL_KINDS, LAYERS
from .import_layers import ROOT, active, layer_store

router = APIRouter(prefix="/api/v1/map/georiga", tags=["map"])
_TO_MERCATOR = Transformer.from_crs(4326, 3857, always_xy=True).transform
_STORES = {}
_LOCK = threading.Lock()
MAX_ITEMS = 6
MAX_CANDIDATES = 400
POLYGONAL = {"Polygon", "MultiPolygon"}


def current(kind, root=None):
    """(state, store) of the active complete snapshot, or (None, None)."""
    if kind not in LAYERS:
        raise HTTPException(404, "Nezināms GEO RĪGA slānis.")
    state = active(kind, root or ROOT)
    if state is None:
        return None, None
    path = state["directory"] / "layer.sqlite"
    with _LOCK:
        store = _STORES.get(str(path))
        if store is None:
            store = _STORES[str(path)] = layer_store(kind, path)
    return state, store


def layer_manifest(kind, root=None):
    state, store = current(kind, root)
    layer = LAYERS[kind]
    base = {
        "id": kind,
        "sourceLayer": kind,
        "title": layer.title,
        "attribution": ATTRIBUTION,
        "geometryType": layer.geometry,
        "available": False,
        "complete": False,
    }
    if store is None:
        return base
    manifest = store.manifest()
    detail = next((item for item in manifest.get("layers", []) if item.get("id") == kind), {})
    ready = state["ready"].get("generation") == manifest.get("generation") and manifest.get(
        "complete"
    )
    return {
        **base,
        "available": bool(ready),
        "complete": bool(manifest.get("complete")),
        "tiles": manifest.get("tiles"),
        "minzoom": max(4, int(detail.get("displayMinzoom") or 4)),
        "maxzoom": manifest.get("maxzoom", 16),
        "bounds": manifest.get("bounds"),
        "featureCount": detail.get("featureCount"),
        "sourceRecordCount": detail.get("sourceRows"),
        "legend": detail.get("legend") or [],
        "sourceUrl": detail.get("sourceUrl"),
        "licence": detail.get("licence"),
        "publisher": detail.get("publisher"),
        "importedAt": detail.get("importedAt"),
        "sources": [
            {
                "title": source.get("resourceName") or source.get("packageTitle"),
                "packageUrl": source.get("packageUrl"),
                "publishedAt": source.get("resourceModified"),
                "fetchedAt": source.get("fetchedAt"),
                "sha256": source.get("sha256"),
            }
            for source in detail.get("sources") or []
        ],
    }


@router.get("/manifest")
def manifest(response: Response):
    response.headers["Cache-Control"] = "no-cache"
    return {"layers": {kind: layer_manifest(kind) for kind in LAYERS}}


@router.get("/vector/{kind}/{generation}/{z}/{x}/{y}.mvt")
async def tile(kind: str, generation: str, z: int, x: int, y: int):
    _, store = current(kind)
    if store is None:
        raise HTTPException(503, "Slāņa dati vēl nav sagatavoti.")
    return await store.tile_response(generation, z, x, y)


def detail_items(db, source_ids):
    if not source_ids:
        return {}
    marks = ",".join("?" for _ in source_ids)
    rows = db.execute(
        f"SELECT source_id,items FROM details WHERE source_id IN ({marks})", source_ids
    )
    return {source_id: json.loads(items) for source_id, items in rows}


def _public(item, source_id, index):
    return {
        "id": f"{source_id}:{index}",
        "title": item["title"],
        "facts": [{"label": label, "value": value} for label, value in item["facts"]],
        **({"url": item["url"]} if item.get("url") else {}),
    }


def inspect(kind, lng, lat, zoom, root=None):
    _, store = current(kind, root)
    if store is None:
        return {"items": [], "limited": False, "available": False}
    point = Point(*_TO_MERCATOR(lng, lat))
    # Eight screen pixels at the requested zoom, never less than one metre.
    tolerance = max(1.0, 8 * 2 * WORLD / 256 / 2 ** min(max(zoom, 0), 22))
    west, south, east, north = point.buffer(tolerance).bounds
    with store.connect() as db:
        rows = db.execute(
            """SELECT f.source_id,f.geometry FROM spatial s JOIN features f ON f.id=s.id
            WHERE s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=? LIMIT ?""",
            (east, west, north, south, MAX_CANDIDATES + 1),
        ).fetchall()
        hits = []
        for source_id, raw in rows[:MAX_CANDIDATES]:
            geometry = from_wkb(raw)
            if geometry.geom_type in POLYGONAL:
                if geometry.covers(point):
                    hits.append((2, geometry.area, source_id))
            else:
                distance = geometry.distance(point)
                if distance <= tolerance:
                    hits.append((0 if "Point" in geometry.geom_type else 1, distance, source_id))
        hits.sort()
        details = detail_items(db, [hit[2] for hit in hits[: MAX_ITEMS * 2]])
    items = []
    for _, _, source_id in hits:
        for index, item in enumerate(details.get(source_id, [])):
            items.append(_public(item, source_id, index))
    return {
        "items": items[:MAX_ITEMS],
        "limited": len(items) > MAX_ITEMS or len(rows) > MAX_CANDIDATES,
        "available": True,
    }


@router.get("/inspect/{kind}")
def get_inspect(
    kind: str,
    lng: float = Query(ge=20, le=29),
    lat: float = Query(ge=55, le=59),
    zoom: float = Query(default=15, ge=0, le=24),
):
    if not (math.isfinite(lng) and math.isfinite(lat)):
        raise HTTPException(400, "Nederīgs kartes punkts.")
    return inspect(kind, lng, lat, zoom)


def property_facts(designation, root=None, limit=40):
    """Records whose published cadastral designation equals ``designation`` exactly."""
    if not re.fullmatch(r"\d{11}|\d{14}|\d{15}|\d{17}", designation):
        raise HTTPException(400, "Nederīgs kadastra apzīmējums.")
    groups, available = [], False
    for kind in CADASTRAL_KINDS:
        _, store = current(kind, root)
        if store is None:
            continue
        available = True
        with store.connect() as db:
            ids = [
                row[0]
                for row in db.execute(
                    "SELECT DISTINCT source_id FROM designations WHERE designation=? LIMIT ?",
                    (designation, limit + 1),
                )
            ]
            details = detail_items(db, ids[:limit])
            metadata = json.loads(
                db.execute("SELECT metadata FROM layers WHERE kind=?", (kind,)).fetchone()[0]
            )
        items = [
            _public(item, source_id, index)
            for source_id in ids[:limit]
            for index, item in enumerate(details.get(source_id, []))
            # A grouped map feature can list several objects; keep only this one.
            if any(fact == ["Kadastra apzīmējums", designation] for fact in item["facts"])
            or not any(fact[0] == "Kadastra apzīmējums" for fact in item["facts"])
        ]
        if not items:
            continue
        sources = metadata.get("sources") or []
        groups.append(
            {
                "kind": kind,
                "label": LAYERS[kind].cadastral,
                "items": items[:limit],
                "limited": len(ids) > limit or len(items) > limit,
                "source": {
                    "title": LAYERS[kind].title,
                    "url": metadata.get("sourceUrl"),
                    "attribution": ATTRIBUTION,
                    "publishedAt": max(
                        (s.get("resourceModified") or "" for s in sources), default=""
                    )
                    or None,
                    "fetchedAt": max((s.get("fetchedAt") or "" for s in sources), default="")
                    or None,
                },
            }
        )
    return {"designation": designation, "available": available, "groups": groups}


@router.get("/property/{designation}")
def get_property_facts(designation: str, response: Response):
    response.headers["Cache-Control"] = "public, max-age=600"
    return property_facts(designation)
