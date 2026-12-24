"""Map tiles and click details of public DAP nature objects.

A tile is drawn from the point overview, the prepared protected-area raster or a detailed
source export, depending on layer and zoom. Species observation layers are never exposed.
"""

import asyncio
import json
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query, Response

from ..cache import FlightCache
from ..tiles import blank_png
from ..tiles import tile_bounds as _bounds
from . import nature_detail as detail_tiles
from . import nature_overview as overview
from . import nature_raster as boundary_raster
from . import nature_source as source

router = APIRouter(prefix="/api/v1/map/nature", tags=["map"])
_FIELDS = {
    "protectedAreas": ("OBJECTID", "NAME", "CATEGORY", "SITE_CODE", "AREA_DOC", "ESTABLISH_DATE"),
    "natureMonuments": (
        "OBJECTID",
        "LOCALNAME",
        "CATEGORY",
        "SPECIES_LV",
        "HEIGHT",
        "VOLUME",
        "ATIS_DESCRIPTION",
    ),
    "notableTrees": (
        "OBJECTID",
        "LOCALNAME",
        "SPECIES_LV",
        "HEIGHT",
        "CIRCUMF_1_3",
        "CIRC_LAND1_3",
    ),
}
_SLOTS = threading.BoundedSemaphore(6)
_FLIGHT_CACHE = FlightCache(
    256, 24 * 1024 * 1024, _SLOTS, "Dabas datu avots ir aizņemts; mēģiniet vēlreiz", wait=30
)
_CACHE = _FLIGHT_CACHE.items
_FLIGHTS = _FLIGHT_CACHE.flights
# The official renderer suppresses small features at national scales. Keep a
# bounded, geometry-only overview snapshot instead of issuing blank exports.
_DETAIL_ZOOM = {"protectedAreas": 8, "natureMonuments": 12, "notableTrees": 13}
_LOCAL_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="nature-local")
# Latvia's bounding box in Web Mercator, deliberately slightly generous.
_LATVIA = (2320000, 7460000, 3160000, 8010000)


def _in_latvia(bounds):
    west, south, east, north = bounds
    return not (east < _LATVIA[0] or west > _LATVIA[2] or north < _LATVIA[1] or south > _LATVIA[3])


def _shows_overview(kind, z):
    return kind == "notableTrees" or z < _DETAIL_ZOOM[kind]


def _check_tile(kind, z, x, y):
    _, minzoom = source.source_layer(kind)
    if not minzoom <= z <= 18 or not 0 <= x < 2**z or not 0 <= y < 2**z:
        raise HTTPException(400, "Nederīga kartes flīze")


def _cached(key: str, load, *, use_slots: bool = True) -> bytes:
    return _FLIGHT_CACHE.get(key, source.TTL, load, use_slots)


def _tile(kind: str, z: int, x: int, y: int):
    source.source_layer(kind)
    bounds = _bounds(z, x, y)
    if not _in_latvia(bounds):
        return blank_png()
    if _shows_overview(kind, z):
        return overview.overview_tile(kind, bounds)
    local = boundary_raster.raster_tile(kind, z, x, y)
    if local is not None:
        return local
    _fetched, data = detail_tiles.metatile(kind, z, x - x % 2, y - y % 2)
    return detail_tiles.crop(data, x % 2, y % 2)


def _tile_version(kind, is_overview, raster, detail):
    if is_overview:
        return overview.FETCHED_AT.get(kind)
    if raster:
        return raster["generation"]
    return detail[0] if detail else "blank"


def _tile_headers(kind, z, raster, detail):
    """Cache and freshness headers for the source that drew the tile."""
    status = overview.overview_status(kind)
    headers = {"Cache-Control": "public, max-age=3600"}
    if _shows_overview(kind, z):
        headers["X-Data-Stale"] = str(status["stale"]).lower()
        if status["fetchedAt"] is not None:
            headers["X-Data-Fetched-At"] = str(status["fetchedAt"])
    elif raster:
        headers["X-Data-Fetched-At"] = str(raster["fetched_at"])
        headers["X-Data-Stale"] = str(time.time() - raster["fetched_at"] >= source.TTL).lower()
    elif detail:
        headers["X-Data-Fetched-At"] = str(detail[0])
        headers["X-Data-Stale"] = str(time.time() - detail[0] >= source.TTL).lower()
    if headers.get("X-Data-Stale") == "true":
        headers["Cache-Control"] = "public, max-age=60"
    return headers


def nature_tile(kind: str, z: int, x: int, y: int, *, detail_override=None):
    _check_tile(kind, z, x, y)
    try:
        # Overview downloads are already serialized per source. Do not occupy
        # the detail-export slots while neighbouring tiles await that snapshot.
        is_overview = _shows_overview(kind, z)
        in_latvia = _in_latvia(_bounds(z, x, y))
        if is_overview and in_latvia:
            overview.overview_points(kind)
        raster = boundary_raster.raster_snapshot(kind, z) if not is_overview else None
        if raster and time.time() - raster["fetched_at"] >= source.TTL:
            boundary_raster.schedule_refresh()
        detail = None
        if not is_overview and not raster and in_latvia:
            detail = detail_override or detail_tiles.metatile(kind, z, x - x % 2, y - y % 2)
        version = _tile_version(kind, is_overview, raster, detail)
        data = _cached(
            f"tile:{kind}:{version}:{z}:{x}:{y}",
            (lambda: detail_tiles.crop(detail[1], x % 2, y % 2))
            if detail
            else (lambda: _tile(kind, z, x, y)),
            use_slots=False,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "DAP kartes avots pašlaik nav pieejams") from exc
    return Response(data, media_type="image/png", headers=_tile_headers(kind, z, raster, detail))


@router.get("/{kind}/{z}/{x}/{y}.png")
async def nature_tile_route(kind: str, z: int, x: int, y: int):
    _check_tile(kind, z, x, y)
    loop = asyncio.get_running_loop()
    detail = None
    inside = _in_latvia(_bounds(z, x, y))
    is_detail = not _shows_overview(kind, z)
    try:
        raster = (
            await loop.run_in_executor(_LOCAL_POOL, boundary_raster.raster_snapshot, kind, z)
            if is_detail
            else None
        )
        if is_detail and not raster and inside:
            mx, my = x - x % 2, y - y % 2
            detail = await loop.run_in_executor(
                _LOCAL_POOL, detail_tiles.stored_metatile, kind, z, mx, my
            )
            if detail is None:
                future = detail_tiles.begin_load(kind, z, mx, my)
                # Waiting HTTP requests use no AnyIO worker tokens. Cancellation
                # of one tile must not cancel the export its neighbours share.
                detail = await asyncio.wait_for(asyncio.shield(asyncio.wrap_future(future)), 30)
        return await loop.run_in_executor(
            _LOCAL_POOL, partial(nature_tile, kind, z, x, y, detail_override=detail)
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "DAP kartes avots pašlaik nav pieejams") from exc


def _text(value):
    if isinstance(value, str):
        return value.strip()[:500] or None
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return str(value)
    return None


# (source field, label, unit); a field with a unit counts only when positive.
_FACTS = (
    ("SPECIES_LV", "Koku suga", ""),
    ("SITE_CODE", "Teritorijas kods", ""),
    ("CATEGORY", "Avota kategorija", ""),
    ("ATIS_DESCRIPTION", "Aizsardzība", ""),
    ("AREA_DOC", "Platība dokumentos", " ha"),
    ("HEIGHT", "Augstums", " m"),
    ("VOLUME", "Tilpums", " m³"),
    ("CIRCUMF_1_3", "Apkārtmērs no sakņu kakla (1,3 m)", " m"),
    ("CIRC_LAND1_3", "Apkārtmērs virs zemes (1,3 m)", " m"),
)


def _inspected_item(kind, attributes, position):
    facts = []
    for field, label, unit in _FACTS:
        value = attributes.get(field)
        if unit and (not isinstance(value, (int, float)) or value <= 0):
            continue
        text = _text(value)
        if text:
            facts.append({"label": label, "value": text + unit})
    title = (
        _text(attributes.get("NAME"))
        or _text(attributes.get("LOCALNAME"))
        or _text(attributes.get("SPECIES_LV"))
        or "Dabas objekts"
    )
    return {"id": f"{kind}-{attributes.get('OBJECTID', position)}", "title": title, "facts": facts}


def _inspection(kind: str, lng: float, lat: float):
    """The first six objects within 15 projected metres of the clicked point, as JSON bytes."""
    layer, _ = source.source_layer(kind)
    x = lng * 20037508.342789244 / 180
    y = math.log(math.tan(math.radians(90 + lat) / 2)) * 6378137
    params = {
        "f": "json",
        "where": "1=1",
        "geometry": f"{x - 15},{y - 15},{x + 15},{y + 15}",
        "geometryType": "esriGeometryEnvelope",
        "inSR": 3857,
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": ",".join(_FIELDS[kind]),
        "returnGeometry": "false",
        "resultRecordCount": 7,
    }
    raw = json.loads(source.download(f"{source.BASE}/{layer}/query?{urlencode(params)}"))
    if "error" in raw or not isinstance(raw.get("features"), list):
        raise ValueError("Invalid provider features")
    result = {
        "items": [
            _inspected_item(kind, feature.get("attributes", {}), position)
            for position, feature in enumerate(raw["features"][:6])
        ],
        "limited": len(raw["features"]) > 6 or bool(raw.get("exceededTransferLimit")),
    }
    return json.dumps(result, ensure_ascii=False).encode()


@router.get("/{kind}/inspect")
def nature_inspect(
    kind: str, lng: float = Query(..., ge=20.8, le=28.4), lat: float = Query(..., ge=55.5, le=58.2)
):
    source.source_layer(kind)
    try:
        # Exact coordinates: rounding could change which side of a boundary was clicked.
        data = _cached(f"inspect:{kind}:{lng}:{lat}", lambda: _inspection(kind, lng, lat))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "DAP dati pašlaik nav pieejami") from exc
    return Response(
        data, media_type="application/json", headers={"Cache-Control": "public, max-age=3600"}
    )


@router.get("/{kind}/status")
def nature_snapshot_status(kind: str):
    source.source_layer(kind)
    overview.adopt_snapshot(kind)
    return overview.overview_status(kind)
