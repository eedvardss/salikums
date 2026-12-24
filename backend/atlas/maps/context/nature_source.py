"""The fixed anonymous DAP map service: allowed layers, bounded download, snapshot folder."""

from urllib.request import Request

from fastapi import HTTPException

from ...core.crawler import USER_AGENT
from ...core.paths import RUNTIME
from ..cache import no_redirect_opener

BASE = "https://ozols.gov.lv/arcgis/rest/services/OZOLS_DABASDATI_PUB_DATU_APMAINA/MapServer"

# Explicitly exclude species observations, habitats and microreserve attributes.
LAYERS = {"protectedAreas": (4, 4), "natureMonuments": (5, 4), "notableTrees": (7, 4)}
MAX_BYTES = 2 * 1024 * 1024
TTL = 3600

# Only public, exact point geometries are persisted. Polygon overview centres
# remain overview-only and can never become detailed boundary representations.
SNAPSHOT_DIR = RUNTIME / "map-nature"
_HTTP = no_redirect_opener("Unexpected provider redirect")


def download(url: str) -> bytes:
    with _HTTP.open(Request(url, headers={"User-Agent": USER_AGENT}), timeout=7) as reply:
        data = reply.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Provider response too large")
    return data


def source_layer(kind: str):
    """(DAP layer number, first visible zoom) of a public kind; anything else is a 404."""
    if kind not in LAYERS:
        raise HTTPException(404, "Nezināms dabas slānis")
    return LAYERS[kind]
