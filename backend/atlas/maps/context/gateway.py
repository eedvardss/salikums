"""Same-origin legends and point information for the official WMS overlays.

The browser never contacts geo-dpps.viss.gov.lv: legend images and
GetFeatureInfo answers for the fixed TAPIS planning and LVĢMC/ĢEO noise and
flood layers are fetched here. Only allowlisted layers are requested; the
upstream JSON is validated and passed through unchanged for the client parser.
"""

import json
import math
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from ...core.crawler import USER_AGENT
from ...core.paths import RUNTIME
from ..cache import FlightCache, no_redirect_opener, write_atomic
from .planning import PLANNING_ENDPOINT, PLANNING_LAYERS
from .rural_layers import XML_INFO, esri_features
from .tiles import GATEWAY_URL as ENVIRONMENT_GATEWAY
from .tiles import LAYERS as ENVIRONMENT_LAYERS

router = APIRouter(prefix="/api/v1/map/gateway", tags=["map"])

LEGENDS = RUNTIME / "map-gateway" / "legends"
LEGEND_TTL = 30 * 86400
INFO_TTL = 600
MAX_BYTES = 2 * 1024 * 1024
WORLD = 20037508.342789244
LATVIA = (20.9, 55.6, 28.3, 58.15)
_HTTP = no_redirect_opener("Unexpected gateway redirect")
_INFO = FlightCache(
    512, 16 * 1024 * 1024, threading.BoundedSemaphore(8), "Kartes avots ir aizņemts", 15
)
_LEGEND_LOCK = threading.Lock()


def source(kind):
    """(endpoint, layer, filter, srs, info format, half box in metres) for an allowlisted overlay."""
    if kind in PLANNING_LAYERS:
        layer, cql, _ = PLANNING_LAYERS[kind]
        # 900913 is the TAPIS service's advertised Web Mercator alias.
        return PLANNING_ENDPOINT, layer, cql, "EPSG:900913", "application/json", 32
    if kind in ENVIRONMENT_LAYERS:
        path, layer, srs = ENVIRONMENT_LAYERS[kind]
        if kind in XML_INFO:
            # ArcGIS WMS: XML only; field outlines are narrow, so a tight box.
            return ENVIRONMENT_GATEWAY + path, layer, None, srs, "text/xml", 12
        if kind == "melioration":
            # Ditches and pipes are hairlines: allow a wider reach around the click.
            return ENVIRONMENT_GATEWAY + path, layer, None, srs, "application/json", 60
        if kind == "forestStands":
            # Stands are small; a tighter box avoids neighbouring parcels.
            return ENVIRONMENT_GATEWAY + path, layer, None, srs, "application/json", 15
        return ENVIRONMENT_GATEWAY + path, layer, None, srs, "application/geojson", 32
    raise HTTPException(404, "Unknown map layer")


def _get(url, accept):
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    with _HTTP.open(request, timeout=12) as response:
        body = response.read(MAX_BYTES + 1)
        content_type = response.headers.get("Content-Type", "")
    if len(body) > MAX_BYTES:
        raise ValueError("Provider response exceeds budget")
    return body, content_type


def feature_info_url(kind, lng, lat):
    endpoint, layer, cql, srs, info_format, half = source(kind)
    x = lng * WORLD / 180
    y = math.log(math.tan((90 + lat) * math.pi / 360)) * 6378137
    params = {
        "SERVICE": "WMS",
        "VERSION": "1.1.1",
        "REQUEST": "GetFeatureInfo",
        "LAYERS": layer,
        "QUERY_LAYERS": layer,
        "STYLES": "",
        "SRS": srs,
        "BBOX": ",".join(str(v) for v in (x - half, y - half, x + half, y + half)),
        "WIDTH": "256",
        "HEIGHT": "256",
        "X": "128",
        "Y": "128",
        "INFO_FORMAT": info_format,
        "FEATURE_COUNT": "7",
    }
    if cql:
        params["CQL_FILTER"] = cql
    return f"{endpoint}?{urlencode(params)}"


@router.get("/{kind}/info")
def feature_info(
    kind: str,
    lng: float = Query(ge=LATVIA[0], le=LATVIA[2]),
    lat: float = Query(ge=LATVIA[1], le=LATVIA[3]),
):
    # The cache key is the rounded point, so the upstream query must use exactly that point.
    lng, lat = round(lng, 6), round(lat, 6)
    url = feature_info_url(kind, lng, lat)

    def load():
        try:
            body, _ = _get(url, "application/json")
            if kind in XML_INFO:
                body = json.dumps(
                    {"type": "FeatureCollection", "features": esri_features(body)}
                ).encode()
            else:
                json.loads(body)
        except (OSError, ValueError) as exc:
            raise HTTPException(502, "Kartes avots pašlaik nav pieejams") from exc
        return body

    body = _INFO.get((kind, lng, lat), INFO_TTL, load)
    return Response(
        body, media_type="application/json", headers={"Cache-Control": "public, max-age=600"}
    )


def legend_url(kind):
    endpoint, layer, *_ = source(kind)
    query = urlencode(
        {
            "SERVICE": "WMS",
            "VERSION": "1.3.0",
            "REQUEST": "GetLegendGraphic",
            "LAYER": layer,
            "FORMAT": "image/png",
        }
    )
    return f"{endpoint}?{query}"


@router.get("/{kind}/legend.png")
def legend(kind: str):
    url = legend_url(kind)
    path = LEGENDS / f"{kind}.png"
    with _LEGEND_LOCK:
        try:
            stored = path.read_bytes()
            fresh = time.time() - path.stat().st_mtime < LEGEND_TTL
        except FileNotFoundError:
            stored, fresh = None, False
        if not fresh:
            try:
                body, content_type = _get(url, "image/png")
                if not content_type.startswith("image/png") or not body.startswith(b"\x89PNG"):
                    raise ValueError("Legend is not a PNG")
                write_atomic(path, body)
                stored = body
            except (OSError, ValueError):
                # A stored legend outlives a provider outage.
                if stored is None:
                    raise HTTPException(502, "Apzīmējumi pašlaik nav pieejami") from None
    return Response(
        stored, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"}
    )
