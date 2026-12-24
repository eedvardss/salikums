"""Prepared official flood/noise/forest tiles, with durable stale-while-refresh.

Only the fixed allowlisted public WMS layers can be requested. Country tiles can be
prepared before traffic, so enabling them does not wait for a remote renderer.
Blank provider tiles stay blank; no inferred risk or invented coverage is added.

Every fetched tile is kept under ``.runtime/map-context-v1/{kind}-{definition hash}`` and served from there
at once. These layers are fixed model outputs (strategic noise 2021/2022, flood
risk 3rd cycle, VMD forest), so a stored tile is refreshed in the background only
after ``ATLAS_MAP_CONTEXT_REFRESH_DAYS`` (30) days; a failed refresh keeps it.
The store is bounded by ``ATLAS_MAP_CONTEXT_CACHE_GB`` (32) and
``ATLAS_MAP_CONTEXT_CACHE_FILES`` (4 million), evicting the longest-unfetched
close-ups first and the prepared national zooms last.
"""

import asyncio
import hashlib
import json
import math
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import suppress
from io import BytesIO
from urllib.parse import urlencode
from urllib.request import Request

from fastapi import APIRouter, HTTPException, Response
from PIL import Image

from ...core.crawler import USER_AGENT
from ...core.paths import RUNTIME
from ..cache import GIB, ByteLRU, DiskBudget, env_number, no_redirect_opener
from ..tiles import (
    LATVIA_LNGLAT,
    blank_png,
    block_bounds,
    checked_tile_bounds,
    country_tiles,
)
from ..tiles import WORLD as HALF
from .rural_layers import NATIVE_ZOOM, RURAL
from .rural_layers import STYLES as RURAL_STYLES

router = APIRouter(prefix="/api/v1/map/context", tags=["map"])
GATEWAY_URL = "https://geo-dpps.viss.gov.lv/api/DPPSPackage/client/"
LAYERS = {
    "floodSea": ("3._cikla_L_556_karVbb/cc6f2ed3-dbfb-42d0-98e1-4d9f10f57fea", "1", "EPSG:3857"),
    "floodSpring": ("3._cikla_L_557_7iFPTq/b7ad025f-833a-4b4f-a845-d5cec9d24092", "1", "EPSG:3857"),
    "floodIce": ("3._cikla_L_558_jIS73E/3322e012-8cb3-4a4c-8acf-a467e25a17b3", "1", "EPSG:3857"),
    "noiseRiga": ("Strategisk_543_0dUmNK/9a89d052-659f-48a8-b951-e09056379daf", "9", "EPSG:3857"),
    "noiseRigaNight": (
        "Strategisk_543_0dUmNK/9a89d052-659f-48a8-b951-e09056379daf",
        "8",
        "EPSG:3857",
    ),
    "noiseRail": ("Strategisk_542_w8ag6R/15236df6-03a0-44b0-b5f7-6b54a8a8ce4d", "0", "EPSG:3857"),
    "noiseAirport": (
        "Strategisk_541_gEG8zU/c4a0baca-5980-44bc-8f33-2e01d89616ec",
        "1",
        "EPSG:3857",
    ),
    "noiseRigaRoad": (
        "Strategisk_543_0dUmNK/9a89d052-659f-48a8-b951-e09056379daf",
        "3",
        "EPSG:3857",
    ),
    "noiseRigaRoadNight": (
        "Strategisk_543_0dUmNK/9a89d052-659f-48a8-b951-e09056379daf",
        "2",
        "EPSG:3857",
    ),
    "noiseRigaRail": (
        "Strategisk_543_0dUmNK/9a89d052-659f-48a8-b951-e09056379daf",
        "5",
        "EPSG:3857",
    ),
    "noiseRigaRailNight": (
        "Strategisk_543_0dUmNK/9a89d052-659f-48a8-b951-e09056379daf",
        "4",
        "EPSG:3857",
    ),
    "noiseRigaAirport": (
        "Strategisk_543_0dUmNK/9a89d052-659f-48a8-b951-e09056379daf",
        "1",
        "EPSG:3857",
    ),
    "noiseRigaAirportNight": (
        "Strategisk_543_0dUmNK/9a89d052-659f-48a8-b951-e09056379daf",
        "0",
        "EPSG:3857",
    ),
    "noiseRigaIndustry": (
        "Strategisk_543_0dUmNK/9a89d052-659f-48a8-b951-e09056379daf",
        "7",
        "EPSG:3857",
    ),
    "noiseRigaIndustryNight": (
        "Strategisk_543_0dUmNK/9a89d052-659f-48a8-b951-e09056379daf",
        "6",
        "EPSG:3857",
    ),
    "noiseRailNight": (
        "Strategisk_542_w8ag6R/15236df6-03a0-44b0-b5f7-6b54a8a8ce4d",
        "1",
        "EPSG:3857",
    ),
    "noiseAirportNight": (
        "Strategisk_541_gEG8zU/c4a0baca-5980-44bc-8f33-2e01d89616ec",
        "0",
        "EPSG:3857",
    ),
    "forestStands": (
        "Meza_zemes_105_vP2w4G/763acc6e-ed49-4b4b-afb5-c3d1d02a513f",
        "vmd_lc_values",
        "EPSG:900913",
    ),
}
# Country atlases are prepared (and checked) for these only; rural layers start at
# close zooms and fill the same persistent store tile by tile on first view.
NATIONAL_LAYERS = tuple(LAYERS)
LAYERS.update(RURAL)
# Official per-layer EX_GeographicBoundingBox from the above WMS endpoints'
# GetCapabilities, checked 2026-10-02. These are advertised model extents, not
# inferred risk boundaries or guessed polygons from transparent imagery.
COVERAGE = {
    "noiseRiga": (23.901978, 56.849429, 24.384704, 57.095034),
    "noiseRigaNight": (23.901906, 56.849422, 24.384946, 57.095648),
    "noiseAirport": (23.893290, 56.823732, 24.047757, 57.033351),
    "noiseRail": (24.018644, 56.803331, 24.640481, 56.962299),
    "noiseRigaRoad": (23.902227, 56.849951, 24.384716, 57.095008),
    "noiseRigaRoadNight": (23.90202, 56.849453, 24.384747, 57.095021),
    "noiseRigaRail": (23.932615, 56.849422, 24.384406, 57.091112),
    "noiseRigaRailNight": (23.932578, 56.8494, 24.384456, 57.091131),
    "noiseRigaAirport": (23.934819, 56.929452, 24.034685, 57.048622),
    "noiseRigaAirportNight": (23.927837, 56.928048, 24.040758, 57.054042),
    "noiseRigaIndustry": (23.939746, 56.868273, 24.304918, 57.070527),
    "noiseRigaIndustryNight": (23.930328, 56.867434, 24.306195, 57.076365),
    "noiseRailNight": (24.024721, 56.810855, 24.636873, 56.958864),
    "noiseAirportNight": (23.869447, 56.809232, 24.064098, 57.05745),
}
ROOT = RUNTIME / "map-context-v1"
# Stored tiles are keyed by what the provider is asked to draw: endpoint, layer, CRS,
# SLD style and native zoom. Editing a definition therefore never serves old images.
DEFINITIONS = {
    kind: hashlib.sha256(
        json.dumps(
            [GATEWAY_URL, *LAYERS[kind], RURAL_STYLES.get(kind), NATIVE_ZOOM.get(kind)]
        ).encode()
    ).hexdigest()[:12]
    for kind in LAYERS
}
TTL = env_number("ATLAS_MAP_CONTEXT_REFRESH_DAYS", 30) * 86400
MAX_BYTES = 2 * 1024 * 1024
MAX_MEMORY = 96 * 1024 * 1024
MAX_DISK = int(env_number("ATLAS_MAP_CONTEXT_CACHE_GB", 32) * GIB)
MAX_FILES = int(env_number("ATLAS_MAP_CONTEXT_CACHE_FILES", 4_000_000))
_CACHE = ByteLRU(1024, MAX_MEMORY, size=lambda item: len(item[0]))
_LOCK = threading.Lock()
_FLIGHTS = {}
_RETRY = {}
_POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="context-map")
_SLOTS = threading.BoundedSemaphore(256)
# Preserve the prepared national views ahead of incidental close-ups.
_BUDGET = DiskBudget(
    lambda: ROOT,
    "*/*/*/*.png",
    lambda: (MAX_DISK, MAX_FILES),
    keep=lambda path: int(path.parts[-3]) <= 8,
)


_HTTP = no_redirect_opener("Unexpected provider redirect")
_EMPTY = blank_png()


def tile_bounds(z, x, y):
    return checked_tile_bounds(z, x, y, 4, 19)


def _in_latvia(bounds):
    west, south, east, north = bounds
    return not (east < 2320000 or west > 3160000 or north < 7460000 or south > 8010000)


def _in_coverage(kind, bounds):
    if not _in_latvia(bounds):
        return False
    extent = COVERAGE.get(kind)
    if extent is None:
        return True
    west, south, east, north = bounds
    minx, maxx = (lng * HALF / 180 for lng in (extent[0], extent[2]))
    miny, maxy = (
        math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137
        for lat in (extent[1], extent[3])
    )
    return not (east < minx or west > maxx or north < miny or south > maxy)


def _url(kind, bounds, width=256, height=256):
    endpoint, layer, crs = LAYERS[kind]
    params = {
        "SERVICE": "WMS",
        "VERSION": "1.1.1",
        "REQUEST": "GetMap",
        "LAYERS": layer,
        "STYLES": "",
        "FORMAT": "image/png",
        "TRANSPARENT": "true",
        "SRS": crs,
        "WIDTH": width,
        "HEIGHT": height,
        "BBOX": ",".join(map(str, bounds)),
    }
    if kind in RURAL_STYLES:
        params["SLD_BODY"] = RURAL_STYLES[kind]
    return GATEWAY_URL + endpoint + "?" + urlencode(params)


def _validate_png(data, size=(256, 256)):
    if len(data) > (MAX_BYTES if size == (256, 256) else 16 * MAX_BYTES):
        raise ValueError("Provider image exceeds budget")
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.size != size:
            raise ValueError("Invalid provider image")
        image.verify()
    return data


def _download(kind, bounds, width, height, timeout, budget):
    request = Request(
        _url(kind, bounds, width, height),
        headers={"User-Agent": USER_AGENT, "Accept": "image/png"},
    )
    with _HTTP.open(request, timeout=timeout) as response:
        return response.read(budget + 1)


def _fetch(kind, bounds):
    return _validate_png(_download(kind, bounds, 256, 256, 15, MAX_BYTES))


def _fetch_metatile(kind, bounds):
    # Twice the geographic extent and twice the pixels preserves native zoom
    # resolution. This is not a stretched parent/overview tile.
    data = _download(kind, bounds, 512, 512, 15, MAX_BYTES * 4)
    if len(data) > MAX_BYTES * 4:
        raise ValueError("Provider metatile exceeds budget")
    return _validate_png(data, (512, 512))


OVERVIEW_MAX_PIXELS = 4096


def _fetch_overview(kind, z, bounds):
    """A 512px metatile for a zoom coarser than the source draws: render the area at its native
    detail (a larger image), shrink it, and lift the alpha so hairlines stay visible."""
    factor = 2 ** (NATIVE_ZOOM[kind] - z)
    size = 512 * factor
    if size > OVERVIEW_MAX_PIXELS:
        raise ValueError("Overview outside the prepared zoom range")
    data = _download(kind, bounds, size, size, 45, MAX_BYTES * 32)
    if len(data) > MAX_BYTES * 32:
        raise ValueError("Provider overview exceeds budget")
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.size != (size, size):
            raise ValueError("Invalid provider image")
        # Premultiplied resampling avoids dark fringes around transparent edges.
        small = (
            image.convert("RGBA")
            .convert("RGBa")
            .resize((512, 512), Image.Resampling.BOX)
            .convert("RGBA")
        )
    gain = min(3.0, 1 + 0.5 * (factor - 1))
    small.putalpha(small.getchannel("A").point(lambda a: min(255, round(a * gain))))
    output = BytesIO()
    small.save(output, "PNG", optimize=True)
    return _validate_png(output.getvalue(), (512, 512))


def _flight_key(key):
    kind, z, x, y = key
    # Already prepared country tiles retain the original exact cache contract.
    return (kind, z, x - x % 2, y - y % 2) if z >= 9 else key


def _load_metatile(key):
    kind, z, x, y = key
    bounds = block_bounds(z, x, y, x + 1, y + 1)
    if z < NATIVE_ZOOM.get(kind, 0):
        data = _fetch_overview(kind, z, bounds)
    else:
        data = _fetch_metatile(kind, bounds)
    fetched = time.time()
    results = {}
    with Image.open(BytesIO(data)) as image:
        image.load()
        for dy in range(2):
            for dx in range(2):
                child = (kind, z, x + dx, y + dy)
                cropped = image.crop((dx * 256, dy * 256, (dx + 1) * 256, (dy + 1) * 256))
                output = BytesIO()
                cropped.save(output, "PNG")
                results[child] = (_validate_png(output.getvalue()), fetched)
    # Decode/crop validation must complete before replacing any cached child.
    for child, value in results.items():
        if _in_coverage(kind, tile_bounds(*child[1:])):
            _save(child, *value)
    return results


def layer_dir(kind):
    return ROOT / f"{kind}-{DEFINITIONS[kind]}"


def tile_path(key):
    kind, z, x, y = key
    return layer_dir(kind) / str(z) / str(x) / f"{y}.png"


def _remember(key, data, fetched):
    _CACHE.put(key, (data, fetched))


def _prune():
    """Bring the store within its limits now (normally triggered by writes)."""
    return _BUDGET.prune()


def _save(key, data, fetched):
    # Read-only cache disks must not discard a valid official response.
    with suppress(OSError):
        _BUDGET.write(tile_path(key), data)
    _remember(key, data, fetched)
    return data, fetched


def _load(key):
    return _save(key, _fetch(key[0], tile_bounds(*key[1:])), time.time())


def _schedule(key):
    key = _flight_key(key)
    with _LOCK:
        if key in _FLIGHTS:
            return _FLIGHTS[key]
        if _RETRY.get(key, 0) > time.monotonic() or not _SLOTS.acquire(blocking=False):
            return None
        future = Future()
        _FLIGHTS[key] = future

    def work():
        try:
            result = _load_metatile(key) if key[1] >= 9 else {key: _load(key)}
            future.set_result(result)
        except Exception as exc:  # noqa: BLE001 - the failure is handed to the waiting request
            with _LOCK:
                _RETRY[key] = time.monotonic() + 30
                if len(_RETRY) > 2048:
                    _RETRY.clear()
            future.set_exception(exc)
        finally:
            with _LOCK:
                _FLIGHTS.pop(key, None)
            _SLOTS.release()

    _POOL.submit(work)
    return future


def _request_tile(kind, z, x, y):
    if kind not in LAYERS:
        raise HTTPException(404, "Nezināms kartes slānis.")
    bounds = tile_bounds(z, x, y)
    if not _in_coverage(kind, bounds):
        return (_EMPTY, time.time()), None, (kind, z, x, y)
    key = (kind, z, x, y)
    cached = _CACHE.get(key)
    if cached is None:
        path = tile_path(key)
        try:
            stat = path.stat()
            if stat.st_size <= MAX_BYTES:
                cached = (_validate_png(path.read_bytes()), stat.st_mtime)
                _remember(key, *cached)
        except (OSError, ValueError):
            pass
    if cached is not None:
        if time.time() - cached[1] > TTL:
            _schedule(key)
        return cached, None, key
    future = _schedule(key)
    if future is None:
        raise HTTPException(503, "Kartes datu avots šobrīd ir aizņemts.")
    return None, future, key


def tile(kind, z, x, y):
    """Synchronous helper for preparation scripts; HTTP waits asynchronously."""
    cached, future, key = _request_tile(kind, z, x, y)
    if cached is not None:
        return cached
    try:
        return future.result(timeout=120)[key]
    except Exception:  # noqa: BLE001 - any upstream failure becomes an error response
        raise HTTPException(502, "Kartes slāni pašlaik neizdevās ielādēt.") from None


@router.get("/{kind}/{z}/{x}/{y}.png")
async def get_tile(kind: str, z: int, x: int, y: int):
    cached, future, key = _request_tile(kind, z, x, y)
    if cached is None:
        try:
            # Cancelling one browser tile must not cancel the shared metatile
            # needed by its other three callers or its background cache write.
            pending = asyncio.wrap_future(future)
            # Retrieve failures even when every browser waiter has gone away.
            pending.add_done_callback(lambda done: None if done.cancelled() else done.exception())
            result = await asyncio.wait_for(asyncio.shield(pending), timeout=120)
            cached = result[key]
        except Exception:  # noqa: BLE001 - any upstream failure becomes an error response
            raise HTTPException(502, "Kartes slāni pašlaik neizdevās ielādēt.") from None
    data, fetched = cached
    headers = {
        "Cache-Control": "public, max-age=86400, stale-while-revalidate=604800",
        "X-Source-Fetched-At": str(int(fetched)),
        "Age": str(int(max(0, time.time() - fetched))),
    }
    if time.time() - fetched > TTL:
        headers["Warning"] = '110 - "Response is stale"'
    return Response(data, media_type="image/png", headers=headers)


def national_tiles(minzoom=4, maxzoom=8):
    return country_tiles(LATVIA_LNGLAT, minzoom, maxzoom)


def _atlas_request(kind, bounds, width, height):
    if kind not in LAYERS or not 1 <= width <= 4096 or not 1 <= height <= 4096:
        raise ValueError("Invalid overview atlas")
    # This runs only in the preparation command, never on a user tile request.
    return _validate_png(
        _download(kind, bounds, width, height, 120, 16 * MAX_BYTES), (width, height)
    )


def prepare_atlas(kind, z, attempts=3):
    keys = [(kind, *xyz) for xyz in national_tiles(z, z)]
    west_x, east_x = min(k[2] for k in keys), max(k[2] for k in keys)
    north_y, south_y = min(k[3] for k in keys), max(k[3] for k in keys)
    # The forest gateway times out large national requests at z8. Split on
    # native tile boundaries; never lower resolution or interpolate pixels.
    block = 4 if kind == "forestStands" else 16
    painted = requests = 0
    for block_y in range(north_y, south_y + 1, block):
        for block_x in range(west_x, east_x + 1, block):
            end_x, end_y = min(east_x, block_x + block - 1), min(south_y, block_y + block - 1)
            bounds = block_bounds(z, block_x, block_y, end_x, end_y)
            width, height = (end_x - block_x + 1) * 256, (end_y - block_y + 1) * 256
            for attempt in range(attempts):
                try:
                    data = _atlas_request(kind, bounds, width, height)
                    requests += 1
                    break
                except Exception:
                    if attempt + 1 == attempts:
                        raise
                    time.sleep(0.5 * 2**attempt)
            fetched = time.time()
            with Image.open(BytesIO(data)) as atlas:
                atlas.load()
                for y in range(block_y, end_y + 1):
                    for x in range(block_x, end_x + 1):
                        key = (kind, z, x, y)
                        left, top = (x - block_x) * 256, (y - block_y) * 256
                        image = atlas.crop((left, top, left + 256, top + 256))
                        output = BytesIO()
                        image.save(output, "PNG")
                        tile_data = output.getvalue()
                        _validate_png(tile_data)
                        _save(key, tile_data, fetched)
                        painted += sum(image.convert("RGBA").getchannel("A").histogram()[1:])
    return {
        "kind": kind,
        "zoom": z,
        "tiles": len(keys),
        "paintedPixels": painted,
        "size": [(east_x - west_x + 1) * 256, (south_y - north_y + 1) * 256],
        "requests": requests,
    }


def readiness(kinds=None, maxzoom=8):
    """No network: verify that every country tile is present and decodable."""
    report = {"complete": True, "freshComplete": True, "missing": 0, "tiles": 0, "coverage": {}}
    for kind in kinds or sorted(NATIONAL_LAYERS):
        for z, x, y in national_tiles(maxzoom=maxzoom):
            bucket = report["coverage"].setdefault(
                f"{kind}:z{z}", {"tiles": 0, "missing": 0, "stale": 0, "paintedPixels": 0}
            )
            bucket["tiles"] += 1
            report["tiles"] += 1
            if not _in_latvia(tile_bounds(z, x, y)):
                continue
            try:
                path = tile_path((kind, z, x, y))
                stat = path.stat()
                if stat.st_size > MAX_BYTES:
                    raise ValueError("Invalid tile size")
                data = _validate_png(path.read_bytes())
                if time.time() - stat.st_mtime > TTL:
                    bucket["stale"] += 1
                    report["freshComplete"] = False
                with Image.open(BytesIO(data)) as image:
                    bucket["paintedPixels"] += sum(
                        image.convert("RGBA").getchannel("A").histogram()[1:]
                    )
            except (OSError, ValueError):
                bucket["missing"] += 1
                report["missing"] += 1
                report["complete"] = report["freshComplete"] = False
    return report


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(
        description="Prepare native-resolution official country atlases, split losslessly into tiles."
    )
    parser.add_argument("--maxzoom", type=int, default=8, choices=range(4, 10))
    parser.add_argument("--minzoom", type=int, default=4, choices=range(4, 10))
    parser.add_argument(
        "--kinds", nargs="+", choices=sorted(LAYERS), default=sorted(NATIONAL_LAYERS)
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Verify country readiness without making network requests.",
    )
    args = parser.parse_args()
    if args.minzoom > args.maxzoom:
        parser.error("minzoom must not exceed maxzoom")
    failures = []
    if not args.status:
        work = [(kind, z) for z in range(args.minzoom, args.maxzoom + 1) for kind in args.kinds]

        def prepare(key):
            try:
                result = prepare_atlas(*key)
                print(json.dumps(result), flush=True)
                return None
            except Exception as exc:  # noqa: BLE001 - one failing item must not stop the run
                failure = {"kind": key[0], "zoom": key[1], "error": str(exc)}
                print(json.dumps(failure), flush=True)
                return failure

        with ThreadPoolExecutor(max_workers=8) as pool:
            failures = [failure for failure in pool.map(prepare, work) if failure]
    report = readiness(args.kinds, args.maxzoom)
    report["failedRequests"] = failures
    print(json.dumps(report, sort_keys=True), flush=True)
    raise SystemExit(0 if report["complete"] and not failures else 1)
