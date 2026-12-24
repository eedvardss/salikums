"""Construction and sales point layers: the prepared snapshot first, the source otherwise.

Country views use cached, bounded grids of source object counts; close views use
source coordinates. Identical viewport requests share one queued job.
"""

import asyncio
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from functools import partial

from fastapi import APIRouter, HTTPException, Query
from fastapi import Request as ASGIRequest
from fastapi.responses import JSONResponse, Response

from ..cache import ByteLRU
from ..tiles import parse_bbox
from . import index as realestate_index
from .property_source import (
    CONSTRUCTION_KINDS,
    LAYER_KINDS,
    TRANSACTIONS,
    build_property_snapshot,
    feature_collection,
    fetch_features,
    fetch_overview,
    outside_latvia,
)

router = APIRouter()
_CACHE = ByteLRU(32, 8 * 1024 * 1024, size=lambda item: len(item[1]))
_LOCK = threading.Lock()
_FETCHES = threading.BoundedSemaphore(4)
_TTL = 900
_POINT_POOL = ThreadPoolExecutor(max_workers=6, thread_name_prefix="property-query")
_POINT_PENDING = {}
_POINT_WAITERS = {}

_OVERVIEW_TTL = 3600
_OVERVIEW_LOCKS = {
    kind: threading.Lock() for kind in ("newBuildings", *CONSTRUCTION_KINDS, *TRANSACTIONS)
}


def _overview_grid(zoom):
    return (0.25, 0.15) if zoom < 8 else (0.1, 0.06)


def _snapshot_result(kind, bounds, limit, zoom):
    snapshot = realestate_index.read_complete(kind, bounds, limit, zoom)
    realestate_index.refresh(kind, build_property_snapshot)
    if snapshot is None:
        return None
    representation, source = snapshot
    result = feature_collection([], bounds, limit, kind)
    result.update(representation)
    if representation["aggregates"]:
        result["source"]["note"] += (
            " Punkti grupēti pieprasītajā kartes apgabalā; "
            "skaits ietver visus šajā apgabalā indeksētos objektus."
        )
    result["source"].update({key: value for key, value in source.items() if key != "note"})
    return result


def _json_response(encoded):
    return Response(
        encoded, media_type="application/json", headers={"Cache-Control": "public, max-age=300"}
    )


def _cached_response(key):
    cached = _CACHE.get(key)
    if cached and cached[0] > time.monotonic():
        return _json_response(cached[1])
    return None


def _save_response(key, result, ttl):
    encoded = json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")
    _CACHE.put(key, (time.monotonic() + ttl, encoded))
    return _json_response(encoded)


@router.get("/api/v1/map/property-layers/{kind}")
async def new_buildings(
    kind: LAYER_KINDS,
    bbox: str = Query(max_length=120),
    limit: int = Query(default=500, ge=1, le=500),
    zoom: float = Query(default=14, ge=0, le=24),
    request: ASGIRequest = None,
):
    parse_bbox(bbox)  # Reject malformed requests before entering the bounded queue.
    key = (kind, bbox, limit, zoom)
    retry = {"Retry-After": "1"}
    future = _join_point_request(key, retry)
    future.add_done_callback(partial(_forget_point_request, key))
    delivery = asyncio.shield(asyncio.wrap_future(future))
    monitor = asyncio.create_task(_disconnected(request)) if request is not None else None
    try:
        return await _deliver_unless_disconnected(delivery, monitor)
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 - any upstream failure becomes an error response
        raise HTTPException(
            503, "Kartes dati šobrīd nav pieejami. Mēģiniet vēlreiz.", headers=retry
        ) from None
    finally:
        await _stop_monitor(monitor)
        _settle_delivery(delivery)
        remaining = _leave_point_request(key, future)
        # Do not cancel shared active work, but discard stale queued viewport jobs
        # after the last browser requester goes away. cancel invokes callbacks.
        if not remaining:
            future.cancel()


def _join_point_request(key, retry):
    """Attach to the queued or running job for this viewport, queueing one when needed."""
    kind, bbox, limit, zoom = key
    with _LOCK:
        future = _POINT_PENDING.get(key)
        if future is None:
            if len(_POINT_PENDING) >= 64:
                raise HTTPException(
                    503, "Kartes dati tiek ielādēti. Mēģiniet vēlreiz.", headers=retry
                )
            future = _POINT_POOL.submit(_property_response, kind, bbox, limit, zoom)
            _POINT_PENDING[key] = future
        _POINT_WAITERS[future] = _POINT_WAITERS.get(future, 0) + 1
    return future


def _forget_point_request(key, completed):
    with _LOCK:
        if _POINT_PENDING.get(key) is completed:
            _POINT_PENDING.pop(key, None)


async def _disconnected(request):
    while (await request.receive())["type"] != "http.disconnect":
        pass


async def _deliver_unless_disconnected(delivery, monitor):
    if monitor is not None:
        done, _ = await asyncio.wait((delivery, monitor), return_when=asyncio.FIRST_COMPLETED)
        if monitor in done:
            # Uvicorn delivers disconnect through ASGI; it need not cancel
            # the route task. Release this waiter without sending data.
            return Response(status_code=499)
    return await delivery


async def _stop_monitor(monitor):
    if monitor is not None:
        monitor.cancel()
        with suppress(asyncio.CancelledError, Exception):
            await monitor


def _settle_delivery(delivery):
    """Consume a finished delivery's exception, or cancel this waiter's pending view of it."""
    if delivery.done() and not delivery.cancelled():
        delivery.exception()
    else:
        delivery.cancel()


def _leave_point_request(key, future):
    """Drop one waiter from the shared job; return how many waiters remain."""
    with _LOCK:
        remaining = _POINT_WAITERS.get(future, 1) - 1
        if remaining:
            _POINT_WAITERS[future] = remaining
        else:
            _POINT_WAITERS.pop(future, None)
            # Detach queued work before cancellation callbacks run: a new
            # requester must never attach to the future we are cancelling.
            if not future.running() and _POINT_PENDING.get(key) is future:
                _POINT_PENDING.pop(key, None)
    return remaining


def _property_response(kind, bbox, limit, zoom):
    bounds = parse_bbox(bbox)
    west, south, east, north = bounds
    if outside_latvia(bounds):
        return JSONResponse(feature_collection([], bounds, limit, kind))
    overview = zoom < 12 or east - west > 0.5 or north - south > 0.35
    grid = _overview_grid(zoom)
    snapshot = _snapshot_result(kind, bounds, limit, zoom)
    if snapshot is not None:
        return JSONResponse(snapshot, headers={"Cache-Control": "public, max-age=300"})
    key = (kind, "overview", grid) if overview else (kind, bounds, limit)
    cached = _cached_response(key)
    if cached is not None:
        return cached
    # Coalesce expensive country aggregates; a second caller reuses the result.
    overview_lock = _OVERVIEW_LOCKS[kind] if overview else None
    if overview_lock and not overview_lock.acquire(timeout=25):
        raise HTTPException(503, "Datu avots aizņemts. Mēģiniet vēlreiz.")
    try:
        return _load_from_source(key, kind, bounds, limit, grid, overview)
    finally:
        if overview_lock:
            overview_lock.release()


def _load_from_source(key, kind, bounds, limit, grid, overview):
    """Fetch and cache a layer response within a fetch slot; upstream failures become 502."""
    acquired = False
    try:
        if overview:
            cached = _cached_response(key)
            if cached is not None:
                return cached
        acquired = _FETCHES.acquire(timeout=20 if overview else 0.1)
        if not acquired:
            raise HTTPException(503, "Datu avots aizņemts. Mēģiniet vēlreiz.")
        result = _layer_result(kind, bounds, limit, grid, overview)
        return _save_response(key, result, _OVERVIEW_TTL if overview else _TTL)
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 - any upstream failure becomes an error response
        raise HTTPException(502, "Slāņa dati šobrīd nav pieejami. Mēģiniet vēlreiz.") from None
    finally:
        if acquired:
            _FETCHES.release()


def _layer_result(kind, bounds, limit, grid, overview):
    if overview:
        return fetch_overview(kind, grid)
    result = feature_collection(fetch_features(bounds, limit, kind), bounds, limit, kind)
    result["mode"] = "detail"
    return result
