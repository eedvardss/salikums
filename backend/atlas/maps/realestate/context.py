"""Exact local cadastral hit testing and source-linked land/building navigation."""

import json
import math
import re
from collections import defaultdict

from fastapi import APIRouter, HTTPException, Query
from pyproj import Transformer
from shapely import from_wkb, to_geojson
from shapely.geometry import Point
from shapely.ops import transform, unary_union

from ..vector import cadastre as store

router = APIRouter(prefix="/api/v1/map/property-context", tags=["map"])
_PROJECT = Transformer.from_crs(4326, 3857, always_xy=True).transform
_SOURCE = "https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atverti-telpiskie-dati"


def index_rows(db, bounds, kind=None, limit=2049):
    minx, miny, maxx, maxy = bounds
    sql = """SELECT f.kind,f.reference,f.geometry,f.properties,f.region FROM spatial s
        JOIN features f ON f.id=s.id WHERE s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=?"""
    args = [maxx, minx, maxy, miny]
    if kind:
        sql += " AND f.kind=?"
        args.append(kind)
    return db.execute(sql + " LIMIT ?", [*args, limit]).fetchall()


def group_objects(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[(row[0], row[1])].append(row)
    return [
        {
            "kind": kind,
            "reference": reference,
            "geometry": unary_union([from_wkb(row[2]) for row in parts]),
            "properties": {
                **json.loads(parts[0][3]),
                **({"area_m2": None} if len(parts) > 1 else {}),
            },
            "region": parts[0][4],
        }
        for (kind, reference), parts in groups.items()
    ]


def _complete_object(db, item):
    """A point/tile window can contain only one part of a cadastral object."""
    if item is None:
        return None
    rows = db.execute(
        "SELECT kind,reference,geometry,properties,region FROM features WHERE kind=? AND reference=?",
        (item["kind"], item["reference"]),
    ).fetchall()
    return group_objects(rows)[0] if rows else item


def _feature(item):
    geometry = transform(store.TO_WGS84, item["geometry"])
    point = geometry.representative_point()
    p = item["properties"]
    area = p.get("area_m2")
    if (
        isinstance(area, bool)
        or not isinstance(area, (int, float))
        or not math.isfinite(area)
        or area <= 0
    ):
        area = None
    return {
        "type": "Feature",
        "geometry": json.loads(to_geojson(geometry)),
        "properties": {
            "kind": item["kind"],
            "reference": item["reference"],
            "region": item["region"],
            "areaM2": area,
            "parcelReference": p.get("parcel_reference"),
            "geometryDate": p.get("source_geometry_date"),
            "sourceModified": p.get("source_modified"),
            "point": {"lng": point.x, "lat": point.y},
        },
    }


def property_context(lng, lat):
    if (
        not math.isfinite(lng)
        or not math.isfinite(lat)
        or not 20 <= lng <= 29
        or not 55 <= lat <= 59
    ):
        raise HTTPException(400, "Nederīgs kartes punkts.")
    point = Point(*_PROJECT(lng, lat))
    with store.connect() as db:
        db.execute("BEGIN")
        metadata = dict(db.execute("SELECT key,value FROM metadata"))
        if metadata.get("complete") != "true":
            raise HTTPException(503, "Kadastra dati vēl tiek sagatavoti.")
        hits = _point_hits(db, point)
        hit = hits[0] if hits else None
        parcel = _complete_object(
            db, next((item for item in hits if item["kind"] == "parcels"), None)
        )
        building = _complete_object(
            db, next((item for item in hits if item["kind"] == "buildings"), None)
        )
        if building:
            parcel = _source_parcel(db, building) or parcel
        buildings, limited = _parcel_buildings(db, parcel) if parcel else ([], False)
        if building and not any(item["reference"] == building["reference"] for item in buildings):
            buildings.append(building)
        buildings.sort(
            key=lambda item: (
                item["reference"] != (building or {}).get("reference"),
                item["reference"],
            )
        )
        limited = limited or len(buildings) > 60
        return {
            "point": {"lng": lng, "lat": lat},
            "parcel": _feature(parcel) if parcel else None,
            "buildings": _building_features(db, buildings[:60]),
            "hit": {"kind": hit["kind"], "reference": hit["reference"]} if hit else None,
            "limited": limited,
            "source": {
                "name": "VZD",
                "url": _SOURCE,
                "licence": "CC BY 4.0",
                "generation": store.public_generation(metadata.get("generation", "")),
            },
        }


def _point_hits(db, point):
    """Objects whose geometry covers the point: buildings first, then smallest."""
    candidates = index_rows(db, point.bounds, limit=257)
    if len(candidates) > 256:
        raise HTTPException(503, "Punktā ir pārāk daudz objektu; izvēlies tuvāku skatu.")
    hits = [item for item in group_objects(candidates) if item["geometry"].covers(point)]
    # Prefer the exact footprint, never a nearby house or a bounding-box hit.
    hits.sort(
        key=lambda item: (item["kind"] != "buildings", item["geometry"].area, item["reference"])
    )
    return hits


def _source_parcel(db, building):
    """The parcel the publisher links the building to, or None."""
    parcel_reference = str(building["properties"].get("parcel_reference", ""))
    if not re.fullmatch(r"\d{11}", parcel_reference):
        return None
    linked = db.execute(
        "SELECT kind,reference,geometry,properties,region FROM features WHERE kind='parcels' AND reference=?",
        (parcel_reference,),
    ).fetchall()
    return group_objects(linked)[0] if linked else None


def _parcel_buildings(db, parcel):
    """Buildings linked to the parcel by source crosswalk or geometry; (buildings, limited)."""
    nearby = index_rows(db, parcel["geometry"].bounds, "buildings")
    buildings = []
    for item in group_objects(nearby[:2048]):
        source_ref = str(item["properties"].get("parcel_reference", ""))
        # Prefer the publisher's parcel crosswalk. Geometry is a labelled
        # fallback, not evidence of ownership or legal property composition.
        linked = source_ref == parcel["reference"]
        spatial = not source_ref and item["geometry"].intersection(parcel["geometry"]).area > 0
        if linked or spatial:
            item["relation"] = "source" if linked else "spatial"
            buildings.append(item)
    return buildings, len(nearby) > 2048


def _building_features(db, buildings):
    features = []
    for item in buildings:
        feature = _feature(_complete_object(db, item))
        feature["properties"]["relation"] = item.get("relation", "point")
        features.append(feature)
    return features


@router.get("")
def get_context(lng: float = Query(ge=20, le=29), lat: float = Query(ge=55, le=59)):
    return property_context(lng, lat)


@router.get("/{kind}/{reference}/companies")
def get_companies(kind: str, reference: str, offset: int = Query(default=0, ge=0, le=10000)):
    from .companies import property_companies

    return property_companies(kind, reference, offset)
