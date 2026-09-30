"""Fixed TAPIS tiles with scale-independent overview symbology and shared cache.

Overview styling changes only symbol appearance, never source geometry or its
classification. At zoom 13+ the original provider style and legend apply.
"""
from collections import OrderedDict
from concurrent.futures import Future
from io import BytesIO
import math
import threading
import time
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from fastapi import APIRouter, HTTPException, Response
from PIL import Image

router = APIRouter(prefix="/api/v1/map/planning", tags=["map"])
_ENDPOINT = "https://geo-dpps.viss.gov.lv/api/DPPSPackage/client/Teritorija_451_GKJOzb/96f059e4-9ed2-479c-976f-dcbed668972f"
_LAYERS = {
    "zoning": ("funkcionalais_zonejums", None, None),
    "restrictions": ("apgrutinatas_teritorijas", None, "#c65a20"),
    "specialConditions": ("teritorijas_ar_ipasiem_noteikumiem", None, "#2563a6"),
    "riskZones": ("riska_teritorijas", None, "#ac2856"),
    "localPlans": ("speka_esosu_planojumu_teritorijas", "kods='40603'", "#8046ad"),
    "detailedPlans": ("speka_esosu_planojumu_teritorijas", "kods='40605'", "#087f8c"),
}
_HALF = 20037508.342789244
_MAX_BYTES = 2 * 1024 * 1024
_CACHE = OrderedDict()
_FLIGHTS = {}
_LOCK = threading.Lock()
_WORKERS = threading.BoundedSemaphore(6)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected planning redirect")


_HTTP = build_opener(_NoRedirect())


def _download(url):
    deadline = time.monotonic() + 14
    chunks, length = [], 0
    with _HTTP.open(Request(url, headers={"User-Agent": "Salikums-map/1.0"}), timeout=10) as response:
        read = getattr(response, "read1", response.read)
        while True:
            chunk = read(min(65536, _MAX_BYTES + 1 - length))
            length += len(chunk)
            if length > _MAX_BYTES or time.monotonic() > deadline:
                raise ValueError("Planning response budget exceeded")
            if not chunk:
                break
            chunks.append(chunk)
    return b"".join(chunks)


def _style(layer, color):
    # Values are exclusively fixed in _LAYERS; no user XML, filters or URLs.
    return (f'<StyledLayerDescriptor version="1.0.0" xmlns="http://www.opengis.net/sld">'
            f'<NamedLayer><Name>{layer}</Name><UserStyle><FeatureTypeStyle><Rule><PolygonSymbolizer>'
            f'<Fill><CssParameter name="fill">{color}</CssParameter><CssParameter name="fill-opacity">0.28</CssParameter></Fill>'
            f'<Stroke><CssParameter name="stroke">{color}</CssParameter><CssParameter name="stroke-width">0.8</CssParameter></Stroke>'
            '</PolygonSymbolizer></Rule></FeatureTypeStyle></UserStyle></NamedLayer></StyledLayerDescriptor>')


def _bounds(z, x, y):
    size = 2 * _HALF / 2**z
    west, north = x * size - _HALF, _HALF - y * size
    return west, north - size, west + size, north


def _mercator(lng, lat):
    return lng * _HALF / 180, math.log(math.tan(math.radians(90 + lat) / 2)) * 6378137


_LATVIA = (*_mercator(20.75, 55.55), *_mercator(28.55, 58.2))


def _tile(kind, z, x, y):
    layer, cql, color = _LAYERS[kind]
    bounds = _bounds(z, x, y)
    if bounds[2] < _LATVIA[0] or bounds[0] > _LATVIA[2] or bounds[3] < _LATVIA[1] or bounds[1] > _LATVIA[3]:
        output = BytesIO()
        Image.new("RGBA", (256, 256)).save(output, "PNG")
        return output.getvalue()
    params = {"SERVICE": "WMS", "VERSION": "1.1.1", "REQUEST": "GetMap", "LAYERS": layer,
              "STYLES": "", "FORMAT": "image/png", "TRANSPARENT": "true", "SRS": "EPSG:900913",
              "WIDTH": 256, "HEIGHT": 256, "BBOX": ",".join(map(str, bounds))}
    if cql:
        params["CQL_FILTER"] = cql
    if z <= 12 and color:
        params["SLD_BODY"] = _style(layer, color)
    data = _download(_ENDPOINT + "?" + urlencode(params))
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.size != (256, 256):
            raise ValueError("Invalid planning image")
        image.verify()
    return data


def _cached(key, load):
    with _LOCK:
        entry = _CACHE.get(key)
        if entry and entry[0] > time.monotonic():
            _CACHE.move_to_end(key)
            return entry[1]
        flight = _FLIGHTS.get(key)
        owner = flight is None
        if owner:
            flight = Future()
            _FLIGHTS[key] = flight
    if not owner:
        return flight.result(timeout=30)
    acquired = False
    try:
        acquired = _WORKERS.acquire(timeout=10)
        if not acquired:
            raise HTTPException(503, "TAPIS avots aizņemts. Mēģiniet vēlreiz.")
        data = load()
        with _LOCK:
            _CACHE[key] = (time.monotonic() + 3600, data)
            _CACHE.move_to_end(key)
            while len(_CACHE) > 256 or sum(len(item[1]) for item in _CACHE.values()) > 24 * 1024 * 1024:
                _CACHE.popitem(last=False)
        flight.set_result(data)
        return data
    except Exception as exc:
        flight.set_exception(exc)
        raise
    finally:
        if acquired:
            _WORKERS.release()
        with _LOCK:
            _FLIGHTS.pop(key, None)


@router.get("/{kind}/{z}/{x}/{y}.png")
def planning_tile(kind: str, z: int, x: int, y: int):
    if kind not in _LAYERS:
        raise HTTPException(404, "Nezināms TAPIS slānis")
    if not 4 <= z <= 20 or not 0 <= x < 2**z or not 0 <= y < 2**z:
        raise HTTPException(400, "Nederīga kartes flīze")
    try:
        data = _cached((kind, z, x, y), lambda: _tile(kind, z, x, y))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "TAPIS kartes avots pašlaik nav pieejams") from exc
    return Response(data, media_type="image/png", headers={"Cache-Control": "public, max-age=900"})
