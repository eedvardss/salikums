"""Local persistent mirror of the OpenFreeMap street basemap (style, vector tiles,
sprites, glyphs, shaded relief).

The browser used to walk a serial chain on every cold load: style -> TileJSON ->
tiles/sprite/glyphs, all from a remote host. Here every piece is fetched once,
kept on disk (and in memory), and served from this machine. Only the fixed
upstream host and validated path shapes are reachable; this is not a proxy.
OpenFreeMap is open data: https://openfreemap.org/ (OSM, OpenMapTiles).
"""
from collections import OrderedDict
from pathlib import Path
import gzip
import json
import os
import re
import threading
import time

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

try:
    import httpx
except ImportError:
    httpx = None

router = APIRouter(prefix="/api/v1/map/base", tags=["map"])
ROOT = Path(__file__).resolve().parents[2] / ".runtime" / "base-map"
HOST = "https://tiles.openfreemap.org"
STYLE_PATH = "/styles/positron"
PLANET_PATH = "/planet"
LOCAL = "/api/v1/map/base"
MAX_ZOOM = 14

_client = (
    httpx.Client(
        follow_redirects=False,
        timeout=httpx.Timeout(8, connect=3, pool=4),
        limits=httpx.Limits(max_connections=24, max_keepalive_connections=24),
        headers={"User-Agent": "salikums-basemap-cache/1.0 (+local mirror)"},
    )
    if httpx
    else None
)
_SLOTS = threading.BoundedSemaphore(16)
_FLIGHTS: dict[str, threading.Event] = {}
_LOCK = threading.Lock()
_MEMORY: OrderedDict[str, bytes] = OrderedDict()
_MEMORY_BYTES = 0
_MEMORY_LIMIT = 192 * 1024**2
_META: dict[str, tuple[float, object]] = {}
_FRESH = 3600
IMMUTABLE = {"Cache-Control": "public, max-age=31536000, immutable", "X-Content-Type-Options": "nosniff"}
DAY = {"Cache-Control": "public, max-age=86400, stale-while-revalidate=604800", "X-Content-Type-Options": "nosniff"}


def _remember(key, body):
    global _MEMORY_BYTES
    with _LOCK:
        old = _MEMORY.pop(key, None)
        if old is not None:
            _MEMORY_BYTES -= len(old)
        _MEMORY[key] = body
        _MEMORY_BYTES += len(body)
        while _MEMORY_BYTES > _MEMORY_LIMIT and _MEMORY:
            _MEMORY_BYTES -= len(_MEMORY.popitem(last=False)[1])


def _recall(key):
    with _LOCK:
        body = _MEMORY.get(key)
        if body is not None:
            _MEMORY.move_to_end(key)
        return body


def _upstream(path):
    if _client is None:
        raise RuntimeError("httpx is required for basemap caching")
    with _SLOTS:
        # Ask for the stored (gzip) form so vector tiles stay compressed on disk.
        response = _client.get(HOST + path, headers={"Accept-Encoding": "gzip"})
    if response.status_code == 404:
        return None, None
    if response.status_code != 200:
        raise RuntimeError(f"basemap upstream HTTP {response.status_code}")
    return response.content, response.headers.get("content-encoding")


def cached_file(key, path, compress=False):
    """Bytes for a fixed upstream path, persisted (gzip-compressed on disk when
    `compress`), or None when the source has no such resource."""
    memory = _recall(key)
    if memory is not None:
        return memory
    file = ROOT / key
    try:
        body = file.read_bytes()
        _remember(key, body)
        return body
    except FileNotFoundError:
        pass
    with _LOCK:
        flight = _FLIGHTS.get(key)
        owner = flight is None
        if owner:
            flight = _FLIGHTS[key] = threading.Event()
    if not owner:
        flight.wait(25)
        try:
            return file.read_bytes()
        except FileNotFoundError:
            raise RuntimeError("basemap resource unavailable")
    try:
        body, _ = _upstream(path)
        if body is None:
            return None
        if compress:
            body = gzip.compress(body, compresslevel=6, mtime=0)
        file.parent.mkdir(parents=True, exist_ok=True)
        tmp = file.with_suffix(file.suffix + f".{threading.get_ident()}.tmp")
        tmp.write_bytes(body)
        os.replace(tmp, file)
        _remember(key, body)
        return body
    finally:
        with _LOCK:
            _FLIGHTS.pop(key, None)
        flight.set()


def _json(path):
    """Small upstream JSON documents, refreshed hourly; stale copy survives outages."""
    now = time.monotonic()
    hit = _META.get(path)
    if hit and now - hit[0] < _FRESH:
        return hit[1]
    file = ROOT / ("meta" + path.replace("/", "_") + ".json")
    try:
        if _client is None:
            raise RuntimeError("httpx missing")
        with _SLOTS:
            response = _client.get(HOST + path)
        if response.status_code != 200:
            raise RuntimeError(response.status_code)
        value = response.json()
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(value))
    except Exception:
        if hit:
            return hit[1]
        value = json.loads(file.read_text())
    _META[path] = (now, value)
    return value


def planet():
    return _json(PLANET_PATH)


def version_of(tilejson):
    match = re.search(r"/planet/([0-9A-Za-z_]+)/\{z\}", tilejson["tiles"][0])
    if not match:
        raise RuntimeError("unexpected TileJSON")
    return match.group(1)


def local_style():
    style = json.loads(json.dumps(_json(STYLE_PATH)))
    tilejson = planet()
    version = version_of(tilejson)
    for name, source in style["sources"].items():
        if source.get("type") == "vector":
            style["sources"][name] = {
                "type": "vector",
                "tiles": [f"{LOCAL}/tiles/{version}/{{z}}/{{x}}/{{y}}.pbf"],
                "minzoom": tilejson.get("minzoom", 0),
                "maxzoom": min(tilejson.get("maxzoom", MAX_ZOOM), MAX_ZOOM),
                **({"attribution": tilejson["attribution"]} if tilejson.get("attribution") else {}),
                **({"bounds": tilejson["bounds"]} if tilejson.get("bounds") else {}),
            }
        elif source.get("type") == "raster":
            source["tiles"] = [re.sub(r"^https://tiles\.openfreemap\.org/natural_earth/", f"{LOCAL}/ne/", t) for t in source["tiles"]]
    if style.get("sprite"):
        style["sprite"] = re.sub(r"^https://tiles\.openfreemap\.org/sprites/", f"{LOCAL}/sprite/", style["sprite"])
    if style.get("glyphs"):
        style["glyphs"] = re.sub(r"^https://tiles\.openfreemap\.org/fonts/", f"{LOCAL}/fonts/", style["glyphs"])
    return style, version


@router.get("/style.json")
def style():
    try:
        document, _ = local_style()
    except Exception as exc:
        raise HTTPException(502, "Kartes fons pagaidām nav pieejams") from exc
    return Response(json.dumps(document, separators=(",", ":")), media_type="application/json", headers={"Cache-Control": "no-cache"})


@router.get("/tiles/{version}/{z}/{x}/{y}.pbf")
def tile(version: str, z: int, x: int, y: int):
    if not re.fullmatch(r"[0-9A-Za-z_]{4,40}", version) or not 0 <= z <= MAX_ZOOM or not (0 <= x < 2**z and 0 <= y < 2**z):
        raise HTTPException(404)
    try:
        body = cached_file(f"tiles/{version}/{z}/{x}/{y}.pbf", f"{PLANET_PATH}/{version}/{z}/{x}/{y}.pbf", compress=True)
    except Exception as exc:
        raise HTTPException(502, "Kartes fragments pagaidām nav pieejams") from exc
    if body is None:
        raise HTTPException(404)
    return Response(body, media_type="application/x-protobuf", headers={**IMMUTABLE, "Content-Encoding": "gzip"})


@router.get("/ne/ne2sr/{z}/{x}/{y}.png")
def relief(z: int, x: int, y: int):
    if not 0 <= z <= 6 or not (0 <= x < 2**z and 0 <= y < 2**z):
        raise HTTPException(404)
    try:
        body = cached_file(f"ne/{z}/{x}/{y}.png", f"/natural_earth/ne2sr/{z}/{x}/{y}.png")
    except Exception as exc:
        raise HTTPException(502) from exc
    if body is None:
        raise HTTPException(404)
    return Response(body, media_type="image/png", headers=DAY)


@router.get("/sprite/{name}/{file}")
def sprite(name: str, file: str):
    # e.g. /sprite/ofm_f384/ofm.json, ofm@2x.png
    match = re.fullmatch(r"(ofm(?:@2x)?)\.(json|png)", file)
    if not re.fullmatch(r"ofm_[0-9a-f]{3,12}", name) or not match:
        raise HTTPException(404)
    try:
        body = cached_file(f"sprite/{name}/{file}", f"/sprites/{name}/{file}")
    except Exception as exc:
        raise HTTPException(502) from exc
    if body is None:
        raise HTTPException(404)
    return Response(body, media_type="application/json" if match.group(2) == "json" else "image/png", headers=DAY)


@router.get("/fonts/{fontstack}/{range_}.pbf")
def glyphs(fontstack: str, range_: str):
    if not re.fullmatch(r"[A-Za-z0-9 %,+\-_]{1,120}", fontstack) or not re.fullmatch(r"[0-9]{1,6}-[0-9]{1,6}", range_):
        raise HTTPException(404)
    key = f"fonts/{fontstack}/{range_}.pbf"
    try:
        body = cached_file(key, f"/fonts/{fontstack.replace(' ', '%20')}/{range_}.pbf")
    except Exception as exc:
        raise HTTPException(502) from exc
    if body is None:
        raise HTTPException(404)
    # Glyph PBFs are stored as served; not gzip-flagged unless upstream said so.
    return Response(body, media_type="application/x-protobuf", headers={**IMMUTABLE})
