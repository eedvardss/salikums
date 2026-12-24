"""Fixed VZD INSPIRE WMS adapter with 256px tiles and bounded shared caching.

Raster tiles are the fallback while the local vector cadastre is unavailable or
incomplete. Each one fetched is kept under ``.runtime/cadastre-raster-v1`` and
served from there at once, across restarts. Parcels change, so a stored tile older
than ``ATLAS_MAP_CADASTRE_REFRESH_HOURS`` (24) is refreshed in the background; a
failed refresh keeps it. The store is bounded by ``ATLAS_MAP_CADASTRE_CACHE_GB``
(16) and ``ATLAS_MAP_CADASTRE_CACHE_FILES`` (2 million), longest-unfetched first.
"""

import json
import math
import threading
import time
from io import BytesIO
from urllib.parse import urlencode
from urllib.request import Request

from fastapi import APIRouter, HTTPException, Query, Response
from PIL import Image

from ...core.crawler import USER_AGENT
from ...core.paths import RUNTIME
from ..cache import (
    GIB,
    FlightCache,
    StoredTiles,
    TileLoading,
    TileStorage,
    env_number,
    no_redirect_opener,
)
from ..tiles import WORLD as _HALF_WORLD
from ..tiles import blank_png, checked_tile_bounds, tile_bounds

try:
    import httpx
except ImportError:  # httpx is an optional dependency; retain the base install path.
    httpx = None

router = APIRouter(prefix="/api/v1/map/cadastre", tags=["map"])
SOURCES = {
    "parcels": (
        (
            "https://geo-dpps.viss.gov.lv/api/DPPSPackage/client/Zemes_vien_296_ko1IlI/"
            "818190b9-5cfd-4435-9707-17ca24f22de5"
        ),
        "CP.CadastralParcel",
    ),
    "buildings": (
        (
            "https://geo-dpps.viss.gov.lv/api/DPPSPackage/client/Ekas_un_bu_219_tpaJSL/"
            "aa10065e-0b8f-43b9-a40e-4834058ae5c4"
        ),
        "BU.Building",
    ),
}
_FIELDS = {
    "parcels": frozenset(
        (
            "nationalcadastralreference",
            "areavalue",
            "areavalue_uom",
            "beginlifespanversion",
            "endlifespanversion",
            "inspireid",
            "label",
        )
    ),
    "buildings": frozenset(
        (
            "name",
            "inspireid",
            "beginlifespanversion",
            "endlifespanversion",
            "currentuse",
            "conditionofconstr",
            "numberoffloorsaboveground",
            "numberofdwellings",
            "numberofbuildingunits",
            "dateofconstruction",
            "heightaboveground",
            "heightaboveground_uom",
        )
    ),
}
_MAX_RESPONSE = 2 * 1024 * 1024
_BUSY = "VZD avots ir aizņemts. Mēģiniet vēlreiz."
# One limit for every request to the VZD renderer: tiles and inspection share it.
_SLOTS = threading.BoundedSemaphore(8)
_FLIGHT_CACHE = FlightCache(256, 64 * 1024 * 1024, _SLOTS, _BUSY, wait=20)
_CACHE = _FLIGHT_CACHE.items
_FLIGHTS = _FLIGHT_CACHE.flights
_HTTP = no_redirect_opener("Unexpected VZD redirect")
_CLIENT = (
    httpx.Client(
        follow_redirects=False,
        timeout=httpx.Timeout(7, connect=3, pool=1),
        limits=httpx.Limits(max_connections=8, max_keepalive_connections=8),
        headers={"User-Agent": USER_AGENT},
    )
    if httpx
    else None
)


def _download(url: str, *, overview: bool = False) -> bytes:
    # A country tile asks the official renderer to generalize much more geometry.
    # Give only that fixed request a slightly larger first-response budget.
    seconds, budget = (12, 15) if overview else (7, 10)
    if _CLIENT is None:
        chunks, length = [], 0
        deadline = time.monotonic() + budget
        with _HTTP.open(Request(url, headers={"User-Agent": USER_AGENT}), timeout=seconds) as reply:
            # read1 returns available socket data instead of waiting to fill a
            # large buffer, so trickling bodies cannot evade the total budget.
            read = getattr(reply, "read1", reply.read)
            while True:
                chunk = read(min(65536, _MAX_RESPONSE + 1 - length))
                length += len(chunk)
                if length > _MAX_RESPONSE or time.monotonic() > deadline:
                    raise ValueError("VZD response budget exceeded")
                if not chunk:
                    break
                chunks.append(chunk)
        data = b"".join(chunks)
    else:
        chunks, length = [], 0
        deadline = time.monotonic() + budget
        options = {"timeout": httpx.Timeout(seconds, connect=3, pool=1)} if overview else {}
        with _CLIENT.stream("GET", url, **options) as reply:
            reply.raise_for_status()
            for chunk in reply.iter_bytes():
                length += len(chunk)
                if length > _MAX_RESPONSE or time.monotonic() > deadline:
                    raise ValueError("VZD response budget exceeded")
                chunks.append(chunk)
        data = b"".join(chunks)
    if len(data) > _MAX_RESPONSE:
        raise ValueError("VZD response too large")
    return data


def _valid_tile(data):
    if len(data) > _MAX_RESPONSE:
        raise ValueError("VZD response too large")
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.size != (256, 256):
            raise ValueError("Invalid VZD image")
        image.verify()
    return data


TILES = StoredTiles(
    RUNTIME / "cadastre-raster-v1",
    env_number("ATLAS_MAP_CADASTRE_REFRESH_HOURS", 24) * 3600,
    _valid_tile,
    TileStorage(
        memory_bytes=64 * 1024 * 1024,
        limits=lambda: (
            int(env_number("ATLAS_MAP_CADASTRE_CACHE_GB", 16) * GIB),
            int(env_number("ATLAS_MAP_CADASTRE_CACHE_FILES", 2_000_000)),
        ),
        max_tile=_MAX_RESPONSE,
    ),
    TileLoading(
        workers=6,  # Of the eight shared slots, two stay free for parcel inspection.
        pending=256,
        busy=_BUSY,
        name="cadastre-tiles",
    ),
)


def _cached(key: str, ttl: int, load) -> bytes:
    return _FLIGHT_CACHE.get(key, ttl, load)


def _kind(kind: str):
    if kind not in SOURCES:
        raise HTTPException(404, "Nezināms Kadastra slānis")
    return SOURCES[kind]


def _mercator(lng, lat):
    return lng * _HALF_WORLD / 180, math.log(math.tan(math.radians(90 + lat) / 2)) * 6378137


_LATVIA = (*_mercator(20.9, 55.6), *_mercator(28.3, 58.15))


def _outside_latvia(bounds):
    return (
        bounds[2] < _LATVIA[0]
        or bounds[0] > _LATVIA[2]
        or bounds[3] < _LATVIA[1]
        or bounds[1] > _LATVIA[3]
    )


def _tile(kind, z, x, y):
    endpoint, layer = _kind(kind)
    bounds = tile_bounds(z, x, y)
    if _outside_latvia(bounds):
        return blank_png()
    params = {
        "SERVICE": "WMS",
        "VERSION": "1.1.1",
        "REQUEST": "GetMap",
        "LAYERS": layer,
        "STYLES": "",
        "FORMAT": "image/png",
        "TRANSPARENT": "true",
        "SRS": "EPSG:3857",
        "WIDTH": 256,
        "HEIGHT": 256,
        "BBOX": ",".join(map(str, bounds)),
    }
    overview = z < 13
    if overview:
        # The published default style suppresses geometry below neighbourhood
        # scale. WMS UserStyle is supported; geom is the official property name.
        color = "#426c5b" if kind == "parcels" else "#3d4d48"
        params["SLD_BODY"] = (
            '<StyledLayerDescriptor version="1.0.0" xmlns="http://www.opengis.net/sld" '
            'xmlns:ogc="http://www.opengis.net/ogc">'
            f"<NamedLayer><Name>{layer}</Name><UserStyle><FeatureTypeStyle><Rule><PolygonSymbolizer>"
            "<Geometry><ogc:PropertyName>geom</ogc:PropertyName></Geometry>"
            f'<Stroke><CssParameter name="stroke">{color}</CssParameter>'
            '<CssParameter name="stroke-width">0.4</CssParameter></Stroke>'
            "</PolygonSymbolizer></Rule></FeatureTypeStyle></UserStyle></NamedLayer></StyledLayerDescriptor>"
        )
    url = endpoint + "?" + urlencode(params)
    with _SLOTS:
        data = _download(url, overview=True) if overview else _download(url)
    return _valid_tile(data)


@router.get("/{kind}/{z}/{x}/{y}.png")
async def cadastre_tile(kind: str, z: int, x: int, y: int):
    _kind(kind)
    bounds = checked_tile_bounds(z, x, y, 4, 20, "Nederīga kartes flīze")
    headers = {"Cache-Control": "public, max-age=3600"}
    if _outside_latvia(bounds):
        return Response(blank_png(), media_type="image/png", headers=headers)
    try:
        data, fetched = await TILES.aget((kind, z, x, y), lambda: _tile(kind, z, x, y))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "VZD kartes avots pašlaik nav pieejams") from exc
    headers["X-Source-Fetched-At"] = str(int(fetched))
    return Response(data, media_type="image/png", headers=headers)


def _coordinate(value):
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
        and abs(value) <= _HALF_WORLD
    )


def _geometry(value):
    """Validate but preserve projected coordinates; conversion remains client-side."""
    if not isinstance(value, dict) or value.get("type") not in ("Polygon", "MultiPolygon"):
        return None
    polygons = (
        [value.get("coordinates")] if value["type"] == "Polygon" else value.get("coordinates")
    )
    if not isinstance(polygons, list) or not polygons or not _valid_polygons(polygons):
        return None
    return {"type": value["type"], "coordinates": value["coordinates"]}


def _valid_polygons(polygons, max_points=20000):
    """Closed rings of finite [x, y] pairs, at most max_points coordinates in all."""
    count = 0
    for polygon in polygons:
        if not isinstance(polygon, list) or not polygon:
            return False
        for ring in polygon:
            if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
                return False
            count += len(ring)
            if count > max_points or not all(_valid_point(point) for point in ring):
                return False
    return True


def _valid_point(point):
    return isinstance(point, list) and len(point) == 2 and all(_coordinate(v) for v in point)


def _inspect(kind, lng, lat):
    endpoint, layer = _kind(kind)
    x, y = _mercator(lng, lat)
    params = {
        "SERVICE": "WMS",
        "VERSION": "1.1.1",
        "REQUEST": "GetFeatureInfo",
        "LAYERS": layer,
        "QUERY_LAYERS": layer,
        "STYLES": "",
        "SRS": "EPSG:3857",
        "BBOX": ",".join(map(str, (x - 32, y - 32, x + 32, y + 32))),
        "WIDTH": 256,
        "HEIGHT": 256,
        "X": 128,
        "Y": 128,
        "INFO_FORMAT": "application/json",
        "FEATURE_COUNT": 1,
    }
    raw = json.loads(_download(endpoint + "?" + urlencode(params)))
    if not isinstance(raw, dict) or not isinstance(raw.get("features"), list):
        raise ValueError("Invalid VZD features")
    features = []
    for feature in raw["features"][:1]:
        if not isinstance(feature, dict) or not isinstance(feature.get("properties"), dict):
            raise ValueError("Invalid VZD feature")
        original = feature["properties"]
        props = {}
        for key in _FIELDS[kind]:
            value = original.get(key)
            if value is None:
                continue
            if isinstance(value, str):
                props[key] = value[:1500]
            elif (
                isinstance(value, (int, float))
                and not isinstance(value, bool)
                and math.isfinite(value)
            ):
                props[key] = value
        geometry = _geometry(feature.get("geometry") or original.get("geom"))
        features.append({"type": "Feature", "properties": props, "geometry": geometry})
    collection = {"type": "FeatureCollection", "features": features}
    return json.dumps(collection, ensure_ascii=False, allow_nan=False).encode()


@router.get("/{kind}/inspect")
def cadastre_inspect(
    kind: str, lng: float = Query(..., ge=20.8, le=28.4), lat: float = Query(..., ge=55.5, le=58.2)
):
    _kind(kind)
    try:
        data = _cached(f"inspect:{kind}:{lng}:{lat}", 300, lambda: _inspect(kind, lng, lat))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "VZD dati pašlaik nav pieejami") from exc
    return Response(
        data, media_type="application/json", headers={"Cache-Control": "public, max-age=300"}
    )
