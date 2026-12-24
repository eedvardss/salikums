"""Display the official PPĢIS public WMS images with bounded local caching.

This is a raster client, not a bulk vector export. Public layer names, CRS,
Fees/AccessConstraints and GetMap responses were verified 2026-10-04. No basemap,
private layers, source feature extraction or inferred coverage is included.
"""

import json
import logging
import math
import re
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from io import BytesIO
from urllib.parse import parse_qsl, urlencode, urlsplit
from urllib.request import Request

import numpy as np
from fastapi import APIRouter, HTTPException, Response
from PIL import Image
from shapely.geometry import Point, shape

from ...core.crawler import USER_AGENT
from ...core.paths import DATA, RUNTIME
from ..cache import ByteLRU, no_redirect_opener, write_atomic
from ..tiles import WORLD as HALF
from ..tiles import blank_png, checked_tile_bounds

router = APIRouter(prefix="/api/v1/map/internet", tags=["map"])
WMS = "https://www.platjoslaskarte.lv/geoserver/ows"
SOURCE = "https://www.platjoslaskarte.lv/"
ATTRIBUTION = "Platjoslas karte · Satiksmes ministrija · Elektroniskie sakari · SPRK"
LAYERS = {
    "internetCoverage": (
        "ppgis:best_connections_public",
        "Kopējais interneta pārklājums",
        (20.692358814737826, 55.58410664563833, 28.64873765272387, 58.08873275874152),
    ),
    "internetFixed": (
        "ppgis:fixed_connections_public",
        "Fiksētā interneta pieejamība",
        (20.896776018427165, 55.66033149942752, 28.36608530205585, 58.01535799368928),
    ),
    "internetMobile": (
        "ppgis:mobile_connections_public",
        "Mobilā interneta pieejamība",
        (20.609849752444834, 55.552546709002364, 28.74585711507119, 58.1653927791858),
    ),
}
ROOT = RUNTIME / "map-internet-grid-v2"
TTL = 86400
MAX_STALE = 7 * TTL
MAX_BYTES = 2 * 1024 * 1024
MAX_MEMORY = 16 * 1024 * 1024
MAX_FILES = 16000
MAX_DISK = 512 * 1024 * 1024
_CACHE = ByteLRU(512, MAX_MEMORY, size=lambda item: len(item[0]))
_LEGEND_CACHE = ByteLRU(42, MAX_MEMORY, size=lambda item: len(item[0]))
_LOCK = threading.Lock()
_BUILD_LOCKS = [threading.Lock() for _ in range(32)]
_NETWORK = threading.BoundedSemaphore(4)
_PRUNE_LOCK = threading.Lock()
_LAST_PRUNE = 0.0
_DETAIL_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="internet-detail")
_DETAIL_LOCK = threading.Lock()
_DETAIL_PENDING = set()
_DETAIL_RETRY = OrderedDict()
_LOG = logging.getLogger(__name__)


_HTTP = no_redirect_opener("Unexpected internet map redirect")
_CLIENT_HEADERS = {"User-Agent": USER_AGENT}
_EMPTY = blank_png()


def tile_bounds(z, x, y):
    return checked_tile_bounds(z, x, y, 5, 18)


def _in_coverage(kind, bounds):
    lon1, lat1, lon2, lat2 = LAYERS[kind][2]
    south, north = (
        math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137 for lat in (lat1, lat2)
    )
    west, east = lon1 * HALF / 180, lon2 * HALF / 180
    return not (bounds[2] < west or bounds[0] > east or bounds[3] < south or bounds[1] > north)


def tile_url(kind, bounds):
    layer = LAYERS[kind][0]
    return (
        WMS
        + "?"
        + urlencode(
            {
                "SERVICE": "WMS",
                "VERSION": "1.3.0",
                "REQUEST": "GetMap",
                "LAYERS": layer,
                "STYLES": "",
                "CRS": "EPSG:3857",
                "BBOX": ",".join(map(str, bounds)),
                "WIDTH": 256,
                "HEIGHT": 256,
                "FORMAT": "image/png",
                "TRANSPARENT": "TRUE",
                "EXCEPTIONS": "XML",
            }
        )
    )


def _validate(data):
    if len(data) > MAX_BYTES:
        raise ValueError("Internet map image exceeds budget")
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.size != (256, 256):
            raise ValueError("Invalid internet map image")
        image.verify()
    return data


GRID_KINDS = {"internetCoverage": "best", "internetMobile": "mobile"}
GRID_STYLE = (DATA / "internet-grid-public.sld").read_text()
# Keep the publisher's speed thresholds/colours; remove only scale gates and
# decorative strokes that obscure small cells in an overview.
GRID_STYLE = re.sub(
    r"<sld:MaxScaleDenominator>.*?</sld:MaxScaleDenominator>|<sld:Stroke>.*?</sld:Stroke>",
    "",
    GRID_STYLE,
    flags=re.DOTALL,
)
GRID_STYLE = re.sub(r">\s+<", "><", GRID_STYLE)


def grid_url(kind, bounds):
    layer = f"ppgis:{GRID_KINDS[kind]}_connections_grid_public"
    style = GRID_STYLE.replace("ppgis:best_connections_grid_public", layer)
    params = dict(parse_qsl(urlsplit(tile_url(kind, bounds)).query))
    params.update(LAYERS=layer, SLD_BODY=style)
    return WMS + "?" + urlencode(params)


def _download_png(url, timeout, what):
    request = Request(url, headers={**_CLIENT_HEADERS, "Accept": "image/png"})
    with _NETWORK, _HTTP.open(request, timeout=timeout) as response:
        if response.headers.get_content_type() != "image/png":
            raise ValueError(f"Internet {what} returned a non-PNG response")
        return response.read(MAX_BYTES + 1)


def _request_image(url):
    return _validate(_download_png(url, 20, "map"))


def grid_tile(kind, z, x, y):
    bounds = tile_bounds(z, x, y)
    if not _in_coverage(kind, bounds):
        return _EMPTY
    key = kind, z, x, y
    cached = _cached(key)
    if cached and time.time() - cached[1] < TTL:
        return cached[0]
    # Wide uncached source requests repeatedly hit the provider render deadline.
    # Request smaller areas directly, then reuse/combine them for every overview.
    if z >= 12:
        try:
            data = _request_image(grid_url(kind, bounds))
            _save(key, data, time.time())
            return data
        except Exception:
            if z >= 14:
                raise
    # Compose actual source pixels, never administrative maxima. Nearest-neighbour
    # downsampling preserves class colours instead of inventing average speeds.
    mosaic = Image.new("RGBA", (512, 512))
    for dy in range(2):
        for dx in range(2):
            data = grid_tile(kind, z + 1, x * 2 + dx, y * 2 + dy)
            with Image.open(BytesIO(data)) as child:
                mosaic.paste(child.convert("RGBA"), (dx * 256, dy * 256))
    out = BytesIO()
    mosaic.resize((256, 256), Image.Resampling.NEAREST).save(out, "PNG")
    data = out.getvalue()
    _save(key, data, time.time())
    return data


def overview_ready(kind):
    return kind in GRID_KINDS and (ROOT / kind / "overview-ready").exists()


def _fetch(kind, bounds):
    z = round(math.log2(2 * HALF / (bounds[2] - bounds[0])))
    if kind in GRID_KINDS:
        if z < 14 and not overview_ready(kind):
            raise HTTPException(503, "Detalizētais pārklājuma režģis tiek sagatavots.")
        width = 2 * HALF / 2**z
        x = round((bounds[0] + HALF) / width)
        y = round((HALF - bounds[3]) / width)
        return grid_tile(kind, z, x, y)
    return _request_image(tile_url(kind, bounds))


# Recolour published speed classes, retaining the original cached source images.
# Transparent/unrecognised pixels stay empty; never infer a speed from basemap pixels.
SPEED_BANDS = [
    ("#C0C0C0", "#64748b", "<2 Mb/s"),
    ("#D5E6C2", "#d73027", "2–10 Mb/s"),
    ("#BCE292", "#ef8a23", "10–30 Mb/s"),
    ("#9EDD68", "#e6bf30", "30–100 Mb/s"),
    ("#80D326", "#1b9e89", "100–300 Mb/s"),
    ("#57B900", "#2878cb", "300–1000 Mb/s"),
    ("#2D9C00", "#7b3fb4", "≥1000 Mb/s"),
]


def _rgb(value):
    return tuple(bytes.fromhex(value[1:]))


_PALETTE = [(_rgb(old), _rgb(new)) for old, new, _ in SPEED_BANDS]
_FAST = {_rgb(band[0]) for band in SPEED_BANDS[4:]}


def _speed_colour(pixel, slow_only):
    alpha = pixel[3]
    if alpha == 0:
        return 0, 0, 0, 0
    old, new = min(
        _PALETTE,
        key=lambda pair: sum((a - b) ** 2 for a, b in zip(pixel[:3], pair[0], strict=True)),
    )
    # PNG antialiasing causes small rounding differences in the source colours.
    if max(abs(a - b) for a, b in zip(pixel[:3], old, strict=True)) > 8:
        return 0, 0, 0, 0
    if slow_only and old in _FAST:
        return 110, 120, 125, round(alpha * 35 / 179)
    return (*new, min(230, round(alpha * 230 / 179)))


@lru_cache(maxsize=128)
def colour_speed_grid(body, slow_only=False):
    with Image.open(BytesIO(body)) as source:
        image = source.convert("RGBA")
    pixels = np.ascontiguousarray(np.asarray(image, dtype=np.uint8)).reshape(-1, 4)
    # Classify each distinct RGBA value once, then remap the whole tile in numpy.
    distinct, inverse = np.unique(pixels.view(np.uint32).ravel(), return_inverse=True)
    mapped = np.array(
        [
            _speed_colour(tuple(int(v) for v in colour), slow_only)
            for colour in distinct.view(np.uint8).reshape(-1, 4)
        ],
        dtype=np.uint8,
    )
    image.frombytes(mapped[inverse.ravel()].tobytes())
    out = BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def _path(key):
    kind, z, x, y = key
    return ROOT / kind / str(z) / str(x) / f"{y}.png"


def _remember(key, data, fetched):
    _CACHE.put(key, (data, fetched))


def _cached(key):
    result = _CACHE.get(key)
    if result:
        return result
    try:
        path = _path(key)
        stat = path.stat()
        if stat.st_size > MAX_BYTES or stat.st_mtime > time.time() + 1:
            return None
        result = _validate(path.read_bytes()), stat.st_mtime
        _remember(key, *result)
        return result
    except (OSError, ValueError):
        return None


def _prune():
    global _LAST_PRUNE
    if time.monotonic() - _LAST_PRUNE < 60 or not _PRUNE_LOCK.acquire(False):
        return
    try:
        _LAST_PRUNE = time.monotonic()
        rows = []
        for path in ROOT.glob("*/*/*/*.png"):
            try:
                stat = path.stat()
                rows.append((stat.st_mtime, stat.st_size, path))
            except OSError:
                continue
        total, count = sum(row[1] for row in rows), len(rows)
        for _, size, path in sorted(rows):
            # Keep bounded national overview levels while detail tiles rotate.
            if int(path.parents[1].name) <= 8:
                continue
            if count <= MAX_FILES and total <= MAX_DISK:
                break
            try:
                path.unlink(missing_ok=True)
                count -= 1
                total -= size
            except OSError:
                pass
    finally:
        _PRUNE_LOCK.release()


def _save(key, data, fetched):
    try:
        write_atomic(_path(key), data)
        _prune()
    except OSError:
        pass  # A read-only cache must not discard a valid upstream response.
    _remember(key, data, fetched)


def _parent_preview(key):
    """Crop real cached grid pixels; never substitute administrative summaries."""
    kind, z, x, y = key
    for parent_z in range(z - 1, 4, -1):
        factor = 2 ** (z - parent_z)
        cached = _cached((kind, parent_z, x // factor, y // factor))
        if not cached or time.time() - cached[1] > MAX_STALE:
            continue
        size = 256 / factor
        left, top = (x % factor) * size, (y % factor) * size
        with Image.open(BytesIO(cached[0])) as source:
            # Floating extent also works when one output tile covers <1 parent pixel.
            image = source.convert("RGBA").transform(
                (256, 256),
                Image.Transform.EXTENT,
                (left, top, left + size, top + size),
                resample=Image.Resampling.NEAREST,
            )
        out = BytesIO()
        image.save(out, "PNG")
        return out.getvalue(), cached[1]
    return None


def _refresh_detail(key):
    try:
        with _BUILD_LOCKS[hash(key) % len(_BUILD_LOCKS)]:
            cached = _cached(key)
            if not cached or time.time() - cached[1] >= TTL:
                kind, z, x, y = key
                data = _fetch(kind, tile_bounds(z, x, y))
                _save(key, data, time.time())
    except Exception:  # noqa: BLE001 - a failed refresh keeps the last good data
        _LOG.warning(
            "Internet detail refresh failed for %s; retaining cached overview", key, exc_info=True
        )
        with _DETAIL_LOCK:
            _DETAIL_RETRY[key] = time.monotonic() + 60
            _DETAIL_RETRY.move_to_end(key)
            while len(_DETAIL_RETRY) > 256:
                _DETAIL_RETRY.popitem(last=False)
    finally:
        with _DETAIL_LOCK:
            _DETAIL_PENDING.discard(key)


def _schedule_detail(key):
    # Bound both active workers and queued work, deduplicate repeated browser requests.
    with _DETAIL_LOCK:
        if (
            key in _DETAIL_PENDING
            or len(_DETAIL_PENDING) >= 4
            or _DETAIL_RETRY.get(key, 0) > time.monotonic()
        ):
            return
        _DETAIL_PENDING.add(key)
    try:
        _DETAIL_POOL.submit(_refresh_detail, key)
    except RuntimeError:
        with _DETAIL_LOCK:
            _DETAIL_PENDING.discard(key)


def get_tile(kind, z, x, y):
    if kind not in LAYERS:
        raise HTTPException(404, "Nezināms interneta slānis.")
    bounds = tile_bounds(z, x, y)
    if not _in_coverage(kind, bounds):
        return _EMPTY, None, False
    if kind in GRID_KINDS and z < 14 and not overview_ready(kind):
        raise HTTPException(503, "Detalizētais pārklājuma režģis tiek sagatavots.")
    key = kind, z, x, y
    # This path must stay outside build locks: another request may be rebuilding
    # hundreds of source tiles. Serve the existing map immediately while it works.
    cached = _cached(key)
    if cached and time.time() - cached[1] < TTL:
        return *cached, False
    if kind in GRID_KINDS:
        preview = (
            cached if cached and time.time() - cached[1] <= MAX_STALE else _parent_preview(key)
        )
        if preview:
            _schedule_detail(key)
            return *preview, True
    with _BUILD_LOCKS[hash(key) % len(_BUILD_LOCKS)]:
        cached = _cached(key)
        if cached and time.time() - cached[1] < TTL:
            return *cached, False
        try:
            data = _fetch(kind, bounds)
        except Exception as exc:
            if cached and time.time() - cached[1] <= MAX_STALE:
                return *cached, True
            raise HTTPException(502, "Platjoslas kartes avots pašlaik nav pieejams.") from exc
        fetched = time.time()
        _save(key, data, fetched)
        return data, fetched, False


def legend_url(kind, z):
    # OGC nominal pixel size is 0.28 mm; same scale as this 256px XYZ tile.
    tile_bounds(z, 0, 0)
    scale_zoom = max(z, 14) if overview_ready(kind) else z
    scale = (2 * HALF / 2**scale_zoom / 256) / 0.00028
    return (
        WMS
        + "?"
        + urlencode(
            {
                "SERVICE": "WMS",
                "VERSION": "1.3.0",
                "REQUEST": "GetLegendGraphic",
                "LAYER": LAYERS[kind][0],
                "FORMAT": "image/png",
                "WIDTH": 22,
                "HEIGHT": 22,
                "SCALE": scale,
                "LEGEND_OPTIONS": "forceTitles:off;forceLabels:on;fontAntiAliasing:on;fontSize:13",
            }
        )
    )


def _fetch_legend(kind, z):
    data = _download_png(legend_url(kind, z), 15, "legend")
    if len(data) > MAX_BYTES:
        raise ValueError("Internet legend exceeds budget")
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or not (1 <= image.width <= 1024 and 1 <= image.height <= 2048):
            raise ValueError("Invalid internet legend")
        image.verify()
    return data


@router.get("/legend/{kind}/{z}.png")
def legend(kind: str, z: int):
    if kind not in LAYERS:
        raise HTTPException(404, "Nezināms interneta slānis.")
    tile_bounds(z, 0, 0)
    key = kind, z, overview_ready(kind)
    with _BUILD_LOCKS[hash(("legend", *key)) % len(_BUILD_LOCKS)]:
        cached = _LEGEND_CACHE.get(key)
        if cached and time.time() - cached[1] < TTL:
            data = cached[0]
        else:
            try:
                data = _fetch_legend(kind, z)
            except Exception as exc:
                raise HTTPException(
                    502, "Platjoslas kartes apzīmējumi pašlaik nav pieejami."
                ) from exc
            _LEGEND_CACHE.put(key, (data, time.time()))
    return Response(
        data,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=3600", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/inspect/{kind}")
def inspect_speed(kind: str, lng: float, lat: float):
    if kind not in GRID_KINDS or not (20 <= lng <= 30 and 55 <= lat <= 59):
        raise HTTPException(400, "Nederīga interneta kartes vieta.")
    return _inspect_speed(kind, round(lng, 6), round(lat, 6), int(time.time() // 3600))


@lru_cache(maxsize=256)
def _inspect_speed(kind, lng, lat, hour):
    x = lng * HALF / 180
    y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137
    layer = f"ppgis:{GRID_KINDS[kind]}_connections_grid_public"
    params = dict(parse_qsl(urlsplit(tile_url(kind, (x - 5, y - 5, x + 5, y + 5))).query))
    params.update(
        REQUEST="GetFeatureInfo",
        LAYERS=layer,
        QUERY_LAYERS=layer,
        INFO_FORMAT="application/json",
        I=128,
        J=128,
        FEATURE_COUNT=10,
    )
    network = "Fiksētais un mobilais" if kind == "internetCoverage" else "Mobilais"
    try:
        request = Request(
            WMS + "?" + urlencode(params), headers={**_CLIENT_HEADERS, "Accept": "application/json"}
        )
        with _NETWORK, _HTTP.open(request, timeout=10) as response:
            body = response.read(128 * 1024 + 1)
        if len(body) > 128 * 1024:
            raise ValueError("Oversized point response")
        items = []
        for feature in json.loads(body).get("features", []):
            speed = feature.get("properties", {}).get("max_download_speed")
            if not isinstance(speed, (int, float)) or not math.isfinite(speed) or speed < 0:
                continue
            if not shape(feature["geometry"]).covers(Point(x, y)):
                continue
            items.append(
                {
                    "id": str(feature.get("id", "grid")),
                    "title": f"{speed:g} Mb/s",
                    "facts": [
                        {
                            "label": "Rādītājs",
                            "value": "Publicētais maksimālais lejupielādes ātrums",
                        },
                        {"label": "Tīkls", "value": network},
                    ],
                    "url": SOURCE,
                }
            )
        return {"items": items, "limited": False}
    except Exception as exc:
        raise HTTPException(502, "Ātruma datus pašlaik neizdevās pārbaudīt.") from exc


@router.get("/manifest")
def manifest():
    return {
        "available": True,
        "gridOverviewReady": {kind: overview_ready(kind) for kind in GRID_KINDS},
        "speedBands": [{"colour": colour, "label": label} for _, colour, label in SPEED_BANDS],
        "mode": "public-wms-raster",
        "source": {
            "publisher": "Satiksmes ministrija / Elektroniskie sakari / SPRK",
            "url": SOURCE,
            "attribution": ATTRIBUTION,
            "licence": None,
            "accessConstraints": "NONE",
            "fees": "NONE",
            "checkedAt": "2026-10-04",
            "usageBasis": "Public WMS GetMap service; no bulk vector redistribution licence asserted",
            "capabilities": WMS + "?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetCapabilities",
        },
        "reportingPeriod": None,
        "detailsUrl": SOURCE,
        "description": (
            "Kopējais un mobilais pārklājums rāda avota režģi arī tālumā; fiksētais — teritoriju "
            "maksimumus un adreses. Pakalpojumu sniedzēji un datu periods pārbaudāmi avota kartē."
        ),
        "layers": {
            kind: {
                "type": "raster",
                "title": title,
                "tiles": [f"/api/v1/map/internet/{kind}/{{z}}/{{x}}/{{y}}.png?v=speed5"],
                "legendTemplate": f"/api/v1/map/internet/legend/{kind}/{{z}}.png?v=speed5",
                "tileSize": 256,
                "minzoom": 5,
                "maxzoom": 18,
                "bounds": list(bounds),
                "attribution": f'<a href="{SOURCE}" target="_blank" rel="noopener noreferrer">{ATTRIBUTION}</a>',
            }
            for kind, (_, title, bounds) in LAYERS.items()
        },
    }


@router.get("/{kind}/{z}/{x}/{y}.png")
def tile(kind: str, z: int, x: int, y: int, slow: bool = False):
    body, fetched, stale = get_tile(kind, z, x, y)
    if kind in GRID_KINDS:
        body = colour_speed_grid(body, slow)
    if kind in GRID_KINDS and z < 14 and not overview_ready(kind):
        cache = "public, max-age=30"
    else:
        cache = "public, max-age=15" if stale else "public, max-age=3600"
    headers = {
        "Cache-Control": cache,
        "X-Content-Type-Options": "nosniff",
        "X-Source-URL": SOURCE,
        "X-Source-Stale": str(stale).lower(),
    }
    if fetched is not None:
        headers["X-Source-Fetched-At"] = str(int(fetched))
    return Response(body, media_type="image/png", headers=headers)
