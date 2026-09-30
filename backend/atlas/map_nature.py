"""Fixed, bounded anonymous DAP map adapter. Never exposes species observation layers."""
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

router = APIRouter(prefix="/api/v1/map/nature", tags=["map"])
_BASE = "https://ozols.gov.lv/arcgis/rest/services/OZOLS_DABASDATI_PUB_DATU_APMAINA/MapServer"
# Explicitly exclude species observations, habitats and microreserve attributes.
LAYERS = {"protectedAreas": (4, 8), "natureMonuments": (5, 12), "notableTrees": (7, 13)}
_FIELDS = {
    "protectedAreas": ("OBJECTID", "NAME", "CATEGORY", "SITE_CODE", "AREA_DOC", "ESTABLISH_DATE"),
    "natureMonuments": ("OBJECTID", "LOCALNAME", "CATEGORY", "SPECIES_LV", "HEIGHT", "VOLUME", "ATIS_DESCRIPTION"),
    "notableTrees": ("OBJECTID", "LOCALNAME", "SPECIES_LV", "HEIGHT", "CIRCUMF_1_3", "CIRC_LAND1_3"),
}
_MAX_BYTES = 2 * 1024 * 1024
_CACHE_BYTES = 24 * 1024 * 1024
_CACHE: OrderedDict[str, tuple[float, bytes]] = OrderedDict()
_FLIGHTS: dict[str, Future] = {}
_LOCK = threading.Lock()
_SLOTS = threading.BoundedSemaphore(6)
_TTL = 3600


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected provider redirect")


_HTTP = build_opener(_NoRedirect())


def _download(url: str) -> bytes:
    with _HTTP.open(Request(url, headers={"User-Agent": "Salikums-map/1.0"}), timeout=7) as reply:
        data = reply.read(_MAX_BYTES + 1)
    if len(data) > _MAX_BYTES:
        raise ValueError("Provider response too large")
    return data


def _cached(key: str, load) -> bytes:
    with _LOCK:
        item = _CACHE.get(key)
        if item and item[0] > time.monotonic():
            _CACHE.move_to_end(key)
            return item[1]
        _CACHE.pop(key, None)
        flight = _FLIGHTS.get(key)
    if flight is not None:
        return flight.result(timeout=9)
    if not _SLOTS.acquire(timeout=1):
        raise HTTPException(503, "Dabas datu avots ir aizņemts; mēģiniet vēlreiz")
    owner = False
    try:
        with _LOCK:
            item = _CACHE.get(key)
            if item and item[0] > time.monotonic():
                _CACHE.move_to_end(key)
                return item[1]
            flight = _FLIGHTS.get(key)
            if flight is None:
                flight = Future()
                _FLIGHTS[key] = flight
                owner = True
        if not owner:
            return flight.result(timeout=9)
        try:
            data = load()
            with _LOCK:
                _CACHE[key] = (time.monotonic() + _TTL, data)
                while len(_CACHE) > 256 or sum(len(v[1]) for v in _CACHE.values()) > _CACHE_BYTES:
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
        _SLOTS.release()


def _kind(kind: str):
    if kind not in LAYERS:
        raise HTTPException(404, "Nezināms dabas slānis")
    return LAYERS[kind]


def _bounds(z: int, x: int, y: int):
    span = 40075016.68557849 / 2**z
    west = -20037508.342789244 + x * span
    north = 20037508.342789244 - y * span
    return west, north - span, west + span, north


def _blank():
    out = BytesIO()
    Image.new("RGBA", (256, 256)).save(out, "PNG")
    return out.getvalue()


def _tile(kind: str, z: int, x: int, y: int):
    layer, _ = _kind(kind)
    bounds = _bounds(z, x, y)
    west, south, east, north = bounds
    # Latvia's bounding box in Web Mercator, deliberately slightly generous.
    if east < 2320000 or west > 3160000 or north < 7460000 or south > 8010000:
        return _blank()
    params = {"f": "image", "bbox": ",".join(map(str, bounds)), "bboxSR": 3857,
              "imageSR": 3857, "size": "256,256", "format": "png32", "transparent": "true",
              "layers": f"show:{layer}"}
    data = _download(f"{_BASE}/export?{urlencode(params)}")
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.size != (256, 256):
            raise ValueError("Invalid provider image")
        image.verify()
    return data


@router.get("/{kind}/{z}/{x}/{y}.png")
def nature_tile(kind: str, z: int, x: int, y: int):
    _, minzoom = _kind(kind)
    if not minzoom <= z <= 18 or not 0 <= x < 2**z or not 0 <= y < 2**z:
        raise HTTPException(400, "Nederīga kartes flīze")
    try:
        data = _cached(f"tile:{kind}:{z}:{x}:{y}", lambda: _tile(kind, z, x, y))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "DAP kartes avots pašlaik nav pieejams") from exc
    return Response(data, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})


def _text(value):
    if isinstance(value, str):
        return value.strip()[:500] or None
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return str(value)
    return None


def _inspection(kind: str, lng: float, lat: float):
    layer, _ = _kind(kind)
    x = lng * 20037508.342789244 / 180
    y = math.log(math.tan(math.radians(90 + lat) / 2)) * 6378137
    params = {"f": "json", "where": "1=1", "geometry": f"{x-15},{y-15},{x+15},{y+15}",
              "geometryType": "esriGeometryEnvelope", "inSR": 3857, "spatialRel": "esriSpatialRelIntersects",
              "outFields": ",".join(_FIELDS[kind]), "returnGeometry": "false", "resultRecordCount": 7}
    raw = json.loads(_download(f"{_BASE}/{layer}/query?{urlencode(params)}"))
    if "error" in raw or not isinstance(raw.get("features"), list):
        raise ValueError("Invalid provider features")
    items = []
    for feature in raw["features"][:6]:
        p = feature.get("attributes", {})
        facts = []
        for field, label, unit in [("SPECIES_LV", "Koku suga", ""), ("SITE_CODE", "Teritorijas kods", ""),
                                    ("CATEGORY", "Avota kategorija", ""), ("ATIS_DESCRIPTION", "Aizsardzība", ""),
                                    ("AREA_DOC", "Platība dokumentos", " ha"), ("HEIGHT", "Augstums", " m"),
                                    ("VOLUME", "Tilpums", " m³"), ("CIRCUMF_1_3", "Apkārtmērs no sakņu kakla (1,3 m)", " m"),
                                    ("CIRC_LAND1_3", "Apkārtmērs virs zemes (1,3 m)", " m")]:
            value = p.get(field)
            if unit and (not isinstance(value, (int, float)) or value <= 0):
                continue
            text = _text(value)
            if text:
                facts.append({"label": label, "value": text + unit})
        title = _text(p.get("NAME")) or _text(p.get("LOCALNAME")) or _text(p.get("SPECIES_LV")) or "Dabas objekts"
        items.append({"id": f"{kind}-{p.get('OBJECTID', len(items))}", "title": title, "facts": facts})
    return json.dumps({"items": items, "limited": len(raw["features"]) > 6 or bool(raw.get("exceededTransferLimit"))}, ensure_ascii=False).encode()


@router.get("/{kind}/inspect")
def nature_inspect(kind: str, lng: float = Query(..., ge=20.8, le=28.4), lat: float = Query(..., ge=55.5, le=58.2)):
    _kind(kind)
    try:
        # Exact coordinates: rounding could change which side of a boundary was clicked.
        data = _cached(f"inspect:{kind}:{lng}:{lat}", lambda: _inspection(kind, lng, lat))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "DAP dati pašlaik nav pieejami") from exc
    return Response(data, media_type="application/json", headers={"Cache-Control": "public, max-age=3600"})
