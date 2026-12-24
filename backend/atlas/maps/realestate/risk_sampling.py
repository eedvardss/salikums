"""The checked property's geometry and its overlap with local vector snapshots."""

import json
import math
import re

from fastapi import HTTPException
from pyproj import Transformer
from shapely import from_wkb, make_valid, prepared
from shapely.errors import GEOSException
from shapely.geometry import Point
from shapely.ops import unary_union

from ..vector import cadastre

TO_MERCATOR = Transformer.from_crs(4326, 3857, always_xy=True).transform


def _union(rows):
    return unary_union([from_wkb(row[0]) for row in rows]) if rows else None


def subject(kind, reference, lng, lat):
    """The checked area (EPSG:3857) with the parcel and building references it came from."""
    result = {
        "parcel": None,
        "building": None,
        "geometry": None,
        "point": Point(*TO_MERCATOR(lng, lat)),
    }
    if reference:
        table = "parcels" if kind == "parcel" else "buildings"
        with cadastre.connect() as db:
            rows = db.execute(
                "SELECT geometry,properties FROM features WHERE kind=? AND reference=?",
                (table, reference),
            ).fetchall()
            if not rows:
                raise HTTPException(404, "Kadastra objekts nav atrasts.")
            result["geometry"] = _union(rows)
            if kind == "parcel":
                result["parcel"] = reference
            else:
                result["building"] = reference
                parent = json.loads(rows[0][1]).get("parcel_reference")
                result["parcel"] = parent if re.fullmatch(r"\d{11}", str(parent or "")) else None
    if result["geometry"] is None:
        result["geometry"] = result["point"]
        with cadastre.connect() as db:
            west, south, east, north = result["point"].bounds
            rows = db.execute(
                "SELECT f.reference,f.geometry FROM spatial s JOIN features f ON f.id=s.id WHERE f.kind='parcels' "
                "AND s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=? LIMIT 64",
                (east, west, north, south),
            ).fetchall()
            result["parcel"] = next(
                (ref for ref, raw in rows if from_wkb(raw).covers(result["point"])), None
            )
    result["geometry"] = (
        result["geometry"] if result["geometry"].is_valid else make_valid(result["geometry"])
    )
    return result


def window(geometry, metres, lat):
    pad = metres / math.cos(math.radians(lat))
    west, south, east, north = geometry.bounds
    return west - pad, south - pad, east + pad, north + pad


def candidates(db, bounds, kind=None, limit=5000):
    west, south, east, north = bounds
    sql = (
        "SELECT f.kind,f.source_id,f.geometry,f.properties FROM spatial s JOIN features f ON f.id=s.id "
        "WHERE s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=?"
    )
    args = [east, west, north, south]
    if kind:
        sql += " AND f.kind=?"
        args.append(kind)
    return db.execute(sql + " LIMIT ?", [*args, limit]).fetchall()


def _share(geometry, area, fast):
    """Share of the checked area covered by a source polygon (1 or 0 for a point)."""
    if not fast.intersects(area):
        return 0.0
    if area.area == 0:
        return 1.0
    try:
        return geometry.intersection(area).area / area.area
    except GEOSException:
        return geometry.buffer(0).intersection(area).area / area.area


def overlaps(db, area, kind=None, bounds=None):
    """[(source_id, properties, share)] of polygons overlapping ``area``."""
    found = []
    for _kind, source_id, raw, props in candidates(db, bounds or area.bounds, kind):
        geometry = from_wkb(raw)
        share = _share(geometry, area, prepared.prep(geometry))
        if share > 0:
            found.append((source_id, json.loads(props), share, _kind))
    return found


def any_within(db, area, metres, lat, kind=None):
    """True when a source geometry lies within ``metres`` (ground) of ``area``.

    The spatial index only narrows candidates: a long river reach or contour has a
    bounding box far larger than the territory it models.
    """
    west, south, east, north = window(area, metres, lat)
    sql = (
        "SELECT f.geometry FROM spatial s JOIN features f ON f.id=s.id "
        "WHERE s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=?"
    )
    args = [east, west, north, south]
    if kind:
        sql += " AND f.kind=?"
        args.append(kind)
    scale = math.cos(math.radians(lat))
    return any(from_wkb(raw).distance(area) * scale <= metres for (raw,) in db.execute(sql, args))


def layer_metadata(store_db, kind):
    row = store_db.execute("SELECT metadata FROM layers WHERE kind=?", (kind,)).fetchone()
    return json.loads(row[0]) if row else {}


def imported(meta):
    """A layer counts only when its snapshot recorded it as completely imported."""
    return meta.get("complete") is True
