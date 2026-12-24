"""Fixed TAPIS tiles with scale-independent overview symbology and shared cache.

Overview styling changes only symbol appearance, never source geometry or its
classification. At zoom 13+ the original provider style and legend apply.

Close-up tiles (zoom 9+) are kept under ``.runtime/map-planning/detail-v2`` and
always served from there at once. Plans change, so a stored tile older than
``ATLAS_MAP_PLANNING_REFRESH_HOURS`` (24) is refreshed in the background; a failed
refresh keeps it. The store is bounded by ``ATLAS_MAP_PLANNING_CACHE_GB`` (16)
and ``ATLAS_MAP_PLANNING_CACHE_FILES`` (2 million), longest-unfetched first.
"""

import asyncio
import json
import math
import os
import shutil
import threading
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import suppress
from datetime import UTC, datetime
from io import BytesIO
from urllib.parse import urlencode
from urllib.request import Request

from fastapi import APIRouter, HTTPException, Response
from PIL import Image

from ...core.crawler import USER_AGENT
from ...core.paths import RUNTIME
from ..cache import GIB, ByteLRU, DiskBudget, env_number, no_redirect_opener
from ..tiles import WORLD as _HALF
from ..tiles import blank_png, block_bounds, checked_tile_bounds
from ..tiles import tile_bounds as _bounds

router = APIRouter(prefix="/api/v1/map/planning", tags=["map"])
PLANNING_ENDPOINT = (
    "https://geo-dpps.viss.gov.lv/api/DPPSPackage/client/Teritorija_451_GKJOzb/"
    "96f059e4-9ed2-479c-976f-dcbed668972f"
)
PLANNING_LAYERS = {
    "zoning": ("funkcionalais_zonejums", None, None),
    "restrictions": ("apgrutinatas_teritorijas", None, "#c65a20"),
    "specialConditions": ("teritorijas_ar_ipasiem_noteikumiem", None, "#2563a6"),
    "riskZones": ("riska_teritorijas", None, "#ac2856"),
    "localPlans": ("speka_esosu_planojumu_teritorijas", "kods='40603'", "#8046ad"),
    "detailedPlans": ("speka_esosu_planojumu_teritorijas", "kods='40605'", "#087f8c"),
}
_MAX_BYTES = 2 * 1024 * 1024
_CACHE = ByteLRU(256, 24 * 1024 * 1024, size=lambda item: len(item[1]))
_FLIGHTS = {}
_LOCK = threading.Lock()
_WORKERS = threading.BoundedSemaphore(6)
PREPARED_DIR = RUNTIME / "map-planning"
_PREPARED_TTL = 24 * 3600
_REFRESH_LOCK = threading.Lock()
_REFRESHING = set()
_REFRESH_RETRY = {}
_REFRESH_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="planning-overview")
_DETAIL_CACHE = ByteLRU(1024, 64 * 1024 * 1024, size=lambda item: len(item[0]))
_DETAIL_FLIGHTS = {}
_DETAIL_RETRY = {}
_DETAIL_LOCK = threading.Lock()
_DETAIL_POOL = ThreadPoolExecutor(max_workers=6, thread_name_prefix="planning-detail")
_DETAIL_PENDING = threading.BoundedSemaphore(24)
_DETAIL_TTL = env_number("ATLAS_MAP_PLANNING_REFRESH_HOURS", 24) * 3600
_DETAIL_MAX_DISK = int(env_number("ATLAS_MAP_PLANNING_CACHE_GB", 16) * GIB)
_DETAIL_MAX_FILES = int(env_number("ATLAS_MAP_PLANNING_CACHE_FILES", 2_000_000))
_DETAIL_BUDGET = DiskBudget(
    lambda: PREPARED_DIR / "detail-v2", "*/*/*/*.png", lambda: (_DETAIL_MAX_DISK, _DETAIL_MAX_FILES)
)
_HTTP = no_redirect_opener("Unexpected planning redirect")


def _download(url, *, prepared=False):
    deadline = time.monotonic() + (60 if prepared else 14)
    chunks, length = [], 0
    with _HTTP.open(
        Request(url, headers={"User-Agent": USER_AGENT}), timeout=45 if prepared else 10
    ) as response:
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
    # Values are exclusively fixed in PLANNING_LAYERS; no user XML, filters or URLs.
    return (
        f'<StyledLayerDescriptor version="1.0.0" xmlns="http://www.opengis.net/sld">'
        f"<NamedLayer><Name>{layer}</Name><UserStyle><FeatureTypeStyle><Rule><PolygonSymbolizer>"
        f'<Fill><CssParameter name="fill">{color}</CssParameter>'
        '<CssParameter name="fill-opacity">0.28</CssParameter></Fill>'
        f'<Stroke><CssParameter name="stroke">{color}</CssParameter>'
        '<CssParameter name="stroke-width">0.8</CssParameter></Stroke>'
        "</PolygonSymbolizer></Rule></FeatureTypeStyle></UserStyle></NamedLayer></StyledLayerDescriptor>"
    )


def _mercator(lng, lat):
    return lng * _HALF / 180, math.log(math.tan(math.radians(90 + lat) / 2)) * 6378137


_LATVIA = (*_mercator(20.75, 55.55), *_mercator(28.55, 58.2))


def _outside_latvia(bounds):
    return (
        bounds[2] < _LATVIA[0]
        or bounds[0] > _LATVIA[2]
        or bounds[3] < _LATVIA[1]
        or bounds[1] > _LATVIA[3]
    )


def _grid(z):
    span = 2 * _HALF / 2**z
    return (
        int((_LATVIA[0] + _HALF) / span),
        int((_HALF - _LATVIA[3]) / span),
        int((_LATVIA[2] + _HALF) / span),
        int((_HALF - _LATVIA[1]) / span),
    )


def _request_params(kind, z, bounds, width=256, height=256):
    layer, cql, color = PLANNING_LAYERS[kind]
    params = {
        "SERVICE": "WMS",
        "VERSION": "1.1.1",
        "REQUEST": "GetMap",
        "LAYERS": layer,
        "STYLES": "",
        "FORMAT": "image/png",
        "TRANSPARENT": "true",
        "SRS": "EPSG:900913",
        "WIDTH": width,
        "HEIGHT": height,
        "BBOX": ",".join(map(str, bounds)),
    }
    if cql:
        params["CQL_FILTER"] = cql
    if z <= 12 and color:
        params["SLD_BODY"] = _style(layer, color)
    return params


def prepare_overview(kind, z):
    """Prepare one complete native-resolution country atlas, then publish atomically."""
    if kind not in PLANNING_LAYERS or z not in range(4, 9):
        raise ValueError("Unsupported prepared overview")
    x0, y0, x1, y1 = _grid(z)
    width, height = (x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256
    params = _request_params(kind, z, block_bounds(z, x0, y0, x1, y1), width, height)
    data = _download(PLANNING_ENDPOINT + "?" + urlencode(params), prepared=True)
    with Image.open(BytesIO(data)) as source:
        if source.format != "PNG" or source.size != (width, height):
            raise ValueError("Invalid prepared planning image")
        source.verify()
    root = PREPARED_DIR / kind / str(z)
    generation = uuid.uuid4().hex
    destination = root / generation
    destination.mkdir(parents=True, exist_ok=False)
    try:
        with Image.open(BytesIO(data)) as source:
            for x in range(x0, x1 + 1):
                for y in range(y0, y1 + 1):
                    left, top = (x - x0) * 256, (y - y0) * 256
                    source.crop((left, top, left + 256, top + 256)).save(
                        destination / f"{x}-{y}.png", "PNG"
                    )
        manifest = {
            "version": 1,
            "fetched_at": time.time(),
            "generation": generation,
            "grid": [x0, y0, x1, y1],
            "source": PLANNING_ENDPOINT,
        }
        temporary = root / (generation + ".json")
        temporary.write_text(json.dumps(manifest))
        os.replace(temporary, root / "current.json")
        # Keep one prior complete generation for in-flight readers; prune older
        # generations only after the new complete set has been published.
        generations = sorted(
            (path for path in root.iterdir() if path.is_dir()),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        for old in generations[2:]:
            if len(old.name) == 32 and all(c in "0123456789abcdef" for c in old.name):
                shutil.rmtree(old, ignore_errors=True)
        return {"kind": kind, "zoom": z, "tiles": (x1 - x0 + 1) * (y1 - y0 + 1), "bytes": len(data)}
    except Exception:
        shutil.rmtree(destination, ignore_errors=True)
        raise


def _refresh(kind, z):
    key = (kind, z)
    with _REFRESH_LOCK:
        if key in _REFRESHING or _REFRESH_RETRY.get(key, 0) > time.monotonic():
            return
        _REFRESHING.add(key)

    def run():
        try:
            prepare_overview(kind, z)
        except Exception:  # noqa: BLE001 - a failed refresh keeps the last good data
            # Keep the last complete generation; avoid retry storms on failures.
            with _REFRESH_LOCK:
                _REFRESH_RETRY[key] = time.monotonic() + 300
        finally:
            with _REFRESH_LOCK:
                _REFRESHING.discard(key)

    _REFRESH_POOL.submit(run)


def _current(kind, z):
    """Validated published country atlas manifest: (root, generation, fetched_at, age)."""
    root = PREPARED_DIR / kind / str(z)
    manifest = json.loads((root / "current.json").read_bytes())
    generation = manifest["generation"]
    if (
        not isinstance(generation, str)
        or len(generation) != 32
        or any(c not in "0123456789abcdef" for c in generation)
    ):
        raise ValueError("Invalid generation")
    if manifest.get("version") != 1 or manifest.get("grid") != list(_grid(z)):
        raise ValueError("Invalid manifest")
    age = time.time() - manifest["fetched_at"]
    if not math.isfinite(age) or age < 0:
        raise ValueError("Invalid timestamp")
    return root, generation, manifest["fetched_at"], age


def _valid_png(source, size=(256, 256)):
    with Image.open(source) as image:
        if image.format != "PNG" or image.size != size:
            raise ValueError("Invalid tile")
        image.verify()


def _prepared_tile(kind, z, x, y):
    if z not in range(4, 9):
        return None
    try:
        root, generation, _, age = _current(kind, z)
        path = root / generation / f"{x}-{y}.png"
        if path.stat().st_size > _MAX_BYTES:
            return None
        data = path.read_bytes()
        _valid_png(BytesIO(data))
        if age > _PREPARED_TTL:
            _refresh(kind, z)
        return data
    except (OSError, ValueError, KeyError, TypeError):
        return None


def prepared_status():
    """Read-only readiness contract: all 366 country tiles must exist and validate."""
    sources = []
    for kind in PLANNING_LAYERS:
        for z in range(4, 9):
            item = {"kind": kind, "zoom": z, "ready": False}
            try:
                root, generation, fetched_at, age = _current(kind, z)
                x0, y0, x1, y1 = _grid(z)
                for x in range(x0, x1 + 1):
                    for y in range(y0, y1 + 1):
                        path = root / generation / f"{x}-{y}.png"
                        if path.stat().st_size > _MAX_BYTES:
                            raise ValueError("Oversized tile")
                        _valid_png(path)
                item.update(
                    ready=True,
                    stale=age > _PREPARED_TTL,
                    fetched_at=fetched_at,
                    tiles=(x1 - x0 + 1) * (y1 - y0 + 1),
                )
            except (OSError, ValueError, KeyError, TypeError):
                pass
            sources.append(item)
    return {"ready": all(item["ready"] for item in sources), "sources": sources}


def _prepared_headers(kind, z):
    try:
        manifest = json.loads((PREPARED_DIR / kind / str(z) / "current.json").read_bytes())
        timestamp = manifest["fetched_at"]
        return {
            "X-Map-Snapshot-Generated": datetime.fromtimestamp(timestamp, UTC).isoformat(),
            "X-Map-Snapshot-State": "stale-refreshing"
            if time.time() - timestamp > _PREPARED_TTL
            else "fresh",
        }
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return {}


def detail_path(key):
    kind, z, x, y = key
    return PREPARED_DIR / "detail-v2" / kind / str(z) / str(x) / f"{y}.png"


def _detail_validate(data):
    if len(data) > _MAX_BYTES:
        raise ValueError("Planning detail exceeds response budget")
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.size != (256, 256):
            raise ValueError("Invalid native-resolution planning detail")
        image.verify()
    return data


def _detail_remember(key, data, fetched):
    _DETAIL_CACHE.put(key, (data, fetched))


def _detail_load(key):
    kind, z, x, y = key
    # Keep native 256px requests. Larger-area metatiles were measured slower
    # in two of three close-up viewports; persistence and async coalescing avoid
    # that cold-load regression without resampling the official image.
    params = _request_params(kind, z, _bounds(z, x, y))
    data = _detail_validate(_download(PLANNING_ENDPOINT + "?" + urlencode(params)))
    fetched = time.time()
    with suppress(OSError):  # A read-only cache disk must not discard a valid provider image.
        _DETAIL_BUDGET.write(detail_path(key), data)
    _detail_remember(key, data, fetched)
    return data, fetched


def _detail_schedule(key):
    with _DETAIL_LOCK:
        if key in _DETAIL_FLIGHTS:
            return _DETAIL_FLIGHTS[key]
        if _DETAIL_RETRY.get(key, 0) > time.monotonic() or not _DETAIL_PENDING.acquire(
            blocking=False
        ):
            return None
        future = Future()
        _DETAIL_FLIGHTS[key] = future

    def run():
        try:
            future.set_result(_detail_load(key))
        except Exception as error:  # noqa: BLE001 - the failure is handed to the waiting request
            with _DETAIL_LOCK:
                _DETAIL_RETRY[key] = time.monotonic() + 30
                if len(_DETAIL_RETRY) > 2048:
                    _DETAIL_RETRY.clear()
            future.set_exception(error)
        finally:
            with _DETAIL_LOCK:
                _DETAIL_FLIGHTS.pop(key, None)
            _DETAIL_PENDING.release()

    try:
        _DETAIL_POOL.submit(run)
    except RuntimeError:
        with _DETAIL_LOCK:
            _DETAIL_FLIGHTS.pop(key, None)
        _DETAIL_PENDING.release()
        return None
    return future


def _detail_cached(key):
    cached = _DETAIL_CACHE.get(key)
    if cached is None:
        try:
            path = detail_path(key)
            stat = path.stat()
            if stat.st_size <= _MAX_BYTES and 0 <= stat.st_mtime <= time.time():
                cached = (_detail_validate(path.read_bytes()), stat.st_mtime)
                _detail_remember(key, *cached)
        except (OSError, ValueError):
            pass
    return cached


def _detail_tile(kind, z, x, y):
    if _outside_latvia(_bounds(z, x, y)):
        return blank_png(), {}
    key = (kind, z, x, y)
    cached = _detail_cached(key)
    if cached is None:
        future = _detail_schedule(key)
        if future is None:
            raise HTTPException(503, "TAPIS avots aizņemts. Mēģiniet vēlreiz.")
        cached = future.result(timeout=30)
    return _detail_render(kind, z, x, y, cached)


def _detail_render(kind, z, x, y, cached):
    key = (kind, z, x, y)
    data, fetched = cached
    stale = time.time() - fetched > _DETAIL_TTL
    if stale:
        _detail_schedule(key)  # Never wait for a refresh when valid geometry exists.
    headers = {
        "X-Map-Snapshot-Generated": datetime.fromtimestamp(fetched, UTC).isoformat(),
        "X-Map-Snapshot-State": "stale-refreshing" if stale else "fresh",
    }
    return data, headers


def _tile(kind, z, x, y):
    _layer, _cql, _color = PLANNING_LAYERS[kind]
    bounds = _bounds(z, x, y)
    if _outside_latvia(bounds):
        return blank_png()
    prepared = _prepared_tile(kind, z, x, y)
    if prepared is not None:
        return prepared
    params = _request_params(kind, z, bounds)
    data = _download(PLANNING_ENDPOINT + "?" + urlencode(params))
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.size != (256, 256):
            raise ValueError("Invalid planning image")
        image.verify()
    return data


def _cached(key, load):
    with _LOCK:
        entry = _CACHE.get(key)
        if entry and entry[0] > time.monotonic():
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
        _CACHE.put(key, (time.monotonic() + 3600, data))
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


def planning_tile(kind: str, z: int, x: int, y: int):
    if kind not in PLANNING_LAYERS:
        raise HTTPException(404, "Nezināms TAPIS slānis")
    checked_tile_bounds(z, x, y, 4, 20, "Nederīga kartes flīze")
    try:
        # Prepared country tiles never wait behind live detail WMS requests.
        data = _prepared_tile(kind, z, x, y)
        headers = _prepared_headers(kind, z) if data is not None else {}
        if data is None:
            if z >= 9:
                data, headers = _detail_tile(kind, z, x, y)
            else:
                data = _cached((kind, z, x, y), lambda: _tile(kind, z, x, y))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "TAPIS kartes avots pašlaik nav pieejams") from exc
    return Response(
        data, media_type="image/png", headers={"Cache-Control": "public, max-age=900", **headers}
    )


@router.get("/{kind}/{z}/{x}/{y}.png")
async def get_planning_tile(kind: str, z: int, x: int, y: int):
    # Await shared network futures without occupying a FastAPI sync worker per
    # pending tile. Disk access alone uses short-lived executor jobs.
    if kind not in PLANNING_LAYERS:
        raise HTTPException(404, "Nezināms TAPIS slānis")
    bounds = checked_tile_bounds(z, x, y, 4, 20, "Nederīga kartes flīze")
    if z < 9:
        return await asyncio.to_thread(planning_tile, kind, z, x, y)
    if _outside_latvia(bounds):
        return planning_tile(kind, z, x, y)
    key = (kind, z, x, y)
    try:
        cached = await asyncio.to_thread(_detail_cached, key)
        if cached is None:
            future = _detail_schedule(key)
            if future is None:
                raise HTTPException(503, "TAPIS avots aizņemts. Mēģiniet vēlreiz.")
            # A superseded browser request must not cancel another caller's work.
            cached = await asyncio.wait_for(asyncio.shield(asyncio.wrap_future(future)), 30)
        data, headers = await asyncio.to_thread(_detail_render, kind, z, x, y, cached)
        cache = (
            "public, max-age=60"
            if headers.get("X-Map-Snapshot-State") == "stale-refreshing"
            else "public, max-age=900"
        )
        return Response(data, media_type="image/png", headers={"Cache-Control": cache, **headers})
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(502, "TAPIS kartes avots pašlaik nav pieejams") from error


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Prepare durable official TAPIS national overviews"
    )
    parser.add_argument("--prepare-overviews", action="store_true")
    parser.add_argument(
        "--status",
        action="store_true",
        help="Check complete prepared coverage without network requests",
    )
    args = parser.parse_args()
    if args.status:
        status = prepared_status()
        print(json.dumps(status), flush=True)
        if not status["ready"]:
            raise SystemExit(1)
    if args.prepare_overviews:
        jobs = [(kind, z) for kind in PLANNING_LAYERS for z in range(4, 9)]

        def prepare(job):
            started = time.monotonic()
            try:
                result = prepare_overview(*job)
                result["seconds"] = round(time.monotonic() - started, 3)
            except Exception as error:  # noqa: BLE001 - one failing item must not stop the run
                result = {"kind": job[0], "zoom": job[1], "error": str(error)}
            print(json.dumps(result), flush=True)
            return result

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(prepare, jobs))
        if any("error" in result for result in results):
            raise SystemExit(1)
