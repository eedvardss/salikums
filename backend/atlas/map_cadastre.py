"""Fixed VZD INSPIRE WMS adapter with 256px tiles and bounded shared caching."""
from collections import OrderedDict
from concurrent.futures import Future
from io import BytesIO
import json
import math
import threading
import time
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from fastapi import APIRouter, HTTPException, Query, Response
from PIL import Image

try:
    import httpx
except ImportError:  # httpx is an optional dependency; retain the base install path.
    httpx = None

router = APIRouter(prefix="/api/v1/map/cadastre", tags=["map"])
_SOURCES = {
    "parcels": ("https://geo-dpps.viss.gov.lv/api/DPPSPackage/client/Zemes_vien_296_ko1IlI/818190b9-5cfd-4435-9707-17ca24f22de5", "CP.CadastralParcel"),
    "buildings": ("https://geo-dpps.viss.gov.lv/api/DPPSPackage/client/Ekas_un_bu_219_tpaJSL/aa10065e-0b8f-43b9-a40e-4834058ae5c4", "BU.Building"),
}
_FIELDS = {
    "parcels": frozenset(("nationalcadastralreference", "areavalue", "areavalue_uom", "beginlifespanversion", "endlifespanversion", "inspireid", "label")),
    "buildings": frozenset(("name", "inspireid", "beginlifespanversion", "endlifespanversion", "currentuse", "conditionofconstr", "numberoffloorsaboveground", "numberofdwellings", "numberofbuildingunits", "dateofconstruction", "heightaboveground", "heightaboveground_uom")),
}
_MAX_RESPONSE = 2 * 1024 * 1024
_MAX_CACHE_BYTES = 64 * 1024 * 1024
_CACHE: OrderedDict[str, tuple[float, bytes]] = OrderedDict()
_LOCK = threading.Lock()
_FLIGHTS: dict[str, Future] = {}
_WORKERS = threading.BoundedSemaphore(8)
_HALF_WORLD = 20037508.342789244


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected VZD redirect")


_HTTP = build_opener(_NoRedirect())
_CLIENT = httpx.Client(follow_redirects=False, timeout=httpx.Timeout(7, connect=3, pool=1),
                       limits=httpx.Limits(max_connections=8, max_keepalive_connections=8),
                       headers={"User-Agent": "Salikums-map/1.0"}) if httpx else None


def _download(url: str, *, overview: bool = False) -> bytes:
    # A country tile asks the official renderer to generalize much more geometry.
    # Give only that fixed request a slightly larger first-response budget.
    seconds, budget = (12, 15) if overview else (7, 10)
    if _CLIENT is None:
        chunks, length = [], 0
        deadline = time.monotonic() + budget
        with _HTTP.open(Request(url, headers={"User-Agent": "Salikums-map/1.0"}), timeout=seconds) as reply:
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


def _cached(key: str, ttl: int, load) -> bytes:
    with _LOCK:
        cached = _CACHE.get(key)
        if cached and cached[0] > time.monotonic():
            _CACHE.move_to_end(key)
            return cached[1]
        _CACHE.pop(key, None)
        flight = _FLIGHTS.get(key)
    if flight is not None:
        return flight.result(timeout=20)
    if not _WORKERS.acquire(timeout=1):
        raise HTTPException(503, "VZD avots ir aizņemts. Mēģiniet vēlreiz.")
    owner = False
    try:
        with _LOCK:
            cached = _CACHE.get(key)
            if cached and cached[0] > time.monotonic():
                _CACHE.move_to_end(key)
                return cached[1]
            flight = _FLIGHTS.get(key)
            if flight is None:
                flight = Future()
                _FLIGHTS[key] = flight
                owner = True
        if not owner:
            return flight.result(timeout=20)
        try:
            data = load()
            with _LOCK:
                _CACHE[key] = (time.monotonic() + ttl, data)
                _CACHE.move_to_end(key)
                while len(_CACHE) > 256 or sum(len(v[1]) for v in _CACHE.values()) > _MAX_CACHE_BYTES:
                    _CACHE.popitem(last=False)
            flight.set_result(data)
            return data
        except Exception as exc:
            flight.set_exception(exc)
            raise
        finally:
            with _LOCK:
                _FLIGHTS.pop(key, None)
    finally:
        _WORKERS.release()


def _kind(kind: str):
    if kind not in _SOURCES:
        raise HTTPException(404, "Nezināms Kadastra slānis")
    return _SOURCES[kind]


def _mercator(lng, lat):
    return lng * _HALF_WORLD / 180, math.log(math.tan(math.radians(90 + lat) / 2)) * 6378137


_LATVIA = (*_mercator(20.9, 55.6), *_mercator(28.3, 58.15))


def _bounds(z, x, y):
    size = 2 * _HALF_WORLD / 2**z
    west, north = x * size - _HALF_WORLD, _HALF_WORLD - y * size
    return west, north - size, west + size, north


def _tile(kind, z, x, y):
    endpoint, layer = _kind(kind)
    bounds = _bounds(z, x, y)
    if bounds[2] < _LATVIA[0] or bounds[0] > _LATVIA[2] or bounds[3] < _LATVIA[1] or bounds[1] > _LATVIA[3]:
        out = BytesIO()
        Image.new("RGBA", (256, 256)).save(out, "PNG")
        return out.getvalue()
    params = {"SERVICE": "WMS", "VERSION": "1.1.1", "REQUEST": "GetMap", "LAYERS": layer,
              "STYLES": "", "FORMAT": "image/png", "TRANSPARENT": "true", "SRS": "EPSG:3857",
              "WIDTH": 256, "HEIGHT": 256, "BBOX": ",".join(map(str, bounds))}
    overview = z < 13
    if overview:
        # The published default style suppresses geometry below neighbourhood
        # scale. WMS UserStyle is supported; geom is the official property name.
        color = "#426c5b" if kind == "parcels" else "#3d4d48"
        params["SLD_BODY"] = (
            '<StyledLayerDescriptor version="1.0.0" xmlns="http://www.opengis.net/sld" xmlns:ogc="http://www.opengis.net/ogc">'
            f'<NamedLayer><Name>{layer}</Name><UserStyle><FeatureTypeStyle><Rule><PolygonSymbolizer>'
            '<Geometry><ogc:PropertyName>geom</ogc:PropertyName></Geometry>'
            f'<Stroke><CssParameter name="stroke">{color}</CssParameter><CssParameter name="stroke-width">0.4</CssParameter></Stroke>'
            '</PolygonSymbolizer></Rule></FeatureTypeStyle></UserStyle></NamedLayer></StyledLayerDescriptor>'
        )
    url = endpoint + "?" + urlencode(params)
    data = _download(url, overview=True) if overview else _download(url)
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.size != (256, 256):
            raise ValueError("Invalid VZD image")
        image.verify()
    return data


@router.get("/{kind}/{z}/{x}/{y}.png")
def cadastre_tile(kind: str, z: int, x: int, y: int):
    _kind(kind)
    if not 4 <= z <= 20 or not 0 <= x < 2**z or not 0 <= y < 2**z:
        raise HTTPException(400, "Nederīga kartes flīze")
    try:
        data = _cached(f"tile:{kind}:{z}:{x}:{y}", 86400, lambda: _tile(kind, z, x, y))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "VZD kartes avots pašlaik nav pieejams") from exc
    return Response(data, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})


def _geometry(value):
    """Validate but preserve projected coordinates; conversion remains client-side."""
    if not isinstance(value, dict) or value.get("type") not in ("Polygon", "MultiPolygon"):
        return None
    polygons = [value.get("coordinates")] if value["type"] == "Polygon" else value.get("coordinates")
    if not isinstance(polygons, list) or not polygons:
        return None
    count = 0
    for polygon in polygons:
        if not isinstance(polygon, list) or not polygon:
            return None
        for ring in polygon:
            if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
                return None
            for point in ring:
                count += 1
                if count > 20000 or not isinstance(point, list) or len(point) != 2:
                    return None
                if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or abs(v) > _HALF_WORLD for v in point):
                    return None
    return {"type": value["type"], "coordinates": value["coordinates"]}


def _inspect(kind, lng, lat):
    endpoint, layer = _kind(kind)
    x, y = _mercator(lng, lat)
    params = {"SERVICE": "WMS", "VERSION": "1.1.1", "REQUEST": "GetFeatureInfo", "LAYERS": layer,
              "QUERY_LAYERS": layer, "STYLES": "", "SRS": "EPSG:3857",
              "BBOX": ",".join(map(str, (x - 32, y - 32, x + 32, y + 32))),
              "WIDTH": 256, "HEIGHT": 256, "X": 128, "Y": 128,
              "INFO_FORMAT": "application/json", "FEATURE_COUNT": 1}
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
            elif isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                props[key] = value
        geometry = _geometry(feature.get("geometry") or original.get("geom"))
        features.append({"type": "Feature", "properties": props, "geometry": geometry})
    return json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, allow_nan=False).encode()


@router.get("/{kind}/inspect")
def cadastre_inspect(kind: str, lng: float = Query(..., ge=20.8, le=28.4), lat: float = Query(..., ge=55.5, le=58.2)):
    _kind(kind)
    try:
        data = _cached(f"inspect:{kind}:{lng}:{lat}", 300, lambda: _inspect(kind, lng, lat))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "VZD dati pašlaik nav pieejami") from exc
    return Response(data, media_type="application/json", headers={"Cache-Control": "public, max-age=300"})
