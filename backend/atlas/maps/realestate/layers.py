"""Fixed-source BIS construction and VZD transaction map queries.

Country views use cached, bounded grids of source object counts; close views use
source coordinates. Older construction cases are not proof of current works.
"""

import asyncio
import csv
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import UTC, date, datetime
from functools import partial
from io import BufferedReader, RawIOBase, TextIOWrapper
from typing import Literal
from urllib.parse import urlencode, urlsplit
from urllib.request import Request

from fastapi import APIRouter, HTTPException, Query
from fastapi import Request as ASGIRequest
from fastapi.responses import JSONResponse, Response

from ...core.crawler import USER_AGENT
from ..cache import ByteLRU, no_redirect_opener
from ..tiles import LATVIA_LNGLAT, parse_bbox

router = APIRouter()
_RESOURCE = "10e7b228-845e-4345-b3c7-4d1774e27b85"
_SOURCE = "https://data.gov.lv/dati/dataset/bis_04lylzfvt9f25h4divvcfq"
_OBJECT_RESOURCE = "f41f3ee3-5040-4c65-8c80-f71495c817d9"
_OBJECT_SOURCE = "https://data.gov.lv/dati/dataset/bis_tln9s3hrpjlnucmjip9r3g"
_KINDS = {"reconstruction": "Pārbūve", "demolition": "Nojaukšana"}
# kind: (coordinate resource, transaction resource, cadastral field, dataset, title)
_TRANSACTIONS = {
    "apartmentTransactions": (
        "a8167c61-7aea-44a6-ad3a-97cb24b78a20",
        "ee3a262f-dfc2-4e87-b74b-440629ee1e31",
        "PregCadNr",
        "darijumi-ar-telpu-grupam",
        "Dzīvokļa darījums",
    ),
    "landTransactions": (
        "5fc55b35-8957-454d-81f1-623218d6b231",
        "a6ea0267-06b6-4f76-93dd-df54d13b5f95",
        "ParCadNr",
        "darijumi-ar-zemes-vienibam",
        "Zemes darījums",
    ),
    "houseTransactions": (
        "4c429cf3-780a-4e59-9672-c17215d75b96",
        "1f84c7ed-be5f-4e53-a939-fcc9ea75f008",
        "BuiCadNr",
        "darijumi-ar-zemes-vienibam-un-buvem",
        "Zemes un ēku darījums",
    ),
}
LAYER_KINDS = Literal[
    "newBuildings",
    "reconstruction",
    "demolition",
    "apartmentTransactions",
    "landTransactions",
    "houseTransactions",
]
_ENDPOINT = "https://data.gov.lv/dati/api/3/action/datastore_search_sql"
_LNG = "Buves_atrasanas_vieta_geografiskais_garums"
_LAT = "Buves_atrasanas_vieta_geografiskais_platums"
_FIELDS = {
    "_id": "id",
    "Buvniecibas_lietas_numurs": "caseNumber",
    "Buves_nosaukums": "title",
    "Buves_adreses_teksts": "address",
    "Buves_kadastra_apzimejums": "cadastralDesignation",
    "Planotais_buves_galvenais_lietosanas_veids": "plannedUse",
}
_CACHE = ByteLRU(32, 8 * 1024 * 1024, size=lambda item: len(item[1]))
_LOCK = threading.Lock()
_FETCHES = threading.BoundedSemaphore(4)
_TTL = 900
_MAX_BYTES = 2 * 1024 * 1024
_POINT_POOL = ThreadPoolExecutor(max_workers=6, thread_name_prefix="property-query")
_POINT_PENDING = {}
_POINT_WAITERS = {}


HTTP = no_redirect_opener()


def _in_latvia(lng, lat):
    west, south, east, north = LATVIA_LNGLAT
    return west <= lng <= east and south <= lat <= north


def _query(bounds, limit, kind="newBuildings"):
    west, south, east, north = bounds
    if kind in _TRANSACTIONS:
        return _transaction_query(bounds, limit, kind)
    if kind == "newBuildings":
        fields = ", ".join(f'"{field}"' for field in (*_FIELDS, _LNG, _LAT))
        resource, condition = _RESOURCE, ""
    else:
        names = [
            f'"{field}"'
            for field in _FIELDS
            if field not in ("Buves_adreses_teksts", "Planotais_buves_galvenais_lietosanas_veids")
        ]
        fields = ", ".join(
            [
                *names,
                f'"{_LNG}"',
                f'"{_LAT}"',
                '"Buves_objekta_adreses_teksts" AS "Buves_adreses_teksts"',
                '"Buvniecibas_veids"',
            ]
        )
        resource = _OBJECT_RESOURCE
        condition = f"AND \"Buvniecibas_veids\" = '{_KINDS[kind]}' "
    # Every identifier is a constant and every interpolated value is validated numeric.
    return (
        f'SELECT {fields} FROM "{resource}" '
        f'WHERE "{_LNG}" BETWEEN {west:.8f} AND {east:.8f} '
        f'AND "{_LAT}" BETWEEN {south:.8f} AND {north:.8f} '
        f'{condition}ORDER BY "_id" LIMIT {limit + 1}'
    )


def transaction_scope(bounds, kind):
    west, south, east, north = bounds
    coord, data, _, _, _ = _TRANSACTIONS[kind]
    # Coordinates are source text with empty values; guarded numeric casts avoid
    # lexical edge errors and never infer a point from an address.
    match = 'AND c."PregCadNr" = d."PregCadNr" ' if kind == "apartmentTransactions" else ""
    if kind == "houseTransactions":
        # The data table stores numeric IDs (loses leading zero), coordinates text.
        match = """AND LTRIM(c."BuiCadNr", '0') = d."BuiCadNr"::text """
    if kind == "landTransactions":
        match = """AND (',' || replace(d."ParCadNrList", ' ', '') || ',') LIKE ('%,' || c."ParCadNr" || ',%') """
    category = """AND d."ObjType" = 'Dz' """ if kind == "apartmentTransactions" else ""
    numeric = 'CASE WHEN c."{0}"::text ~ \'^[0-9]+([.][0-9]+)?$\' THEN c."{0}"::numeric END'
    return (
        f'FROM "{coord}" c JOIN "{data}" d ON c."DeaId" = d."DeaId" {match}'
        f"WHERE {numeric.format('DdE')} BETWEEN {west:.8f} AND {east:.8f} "
        f"AND {numeric.format('DdN')} BETWEEN {south:.8f} AND {north:.8f} {category}"
    )


def _transaction_query(bounds, limit, kind):
    cad = _TRANSACTIONS[kind][2]
    return (
        f'SELECT DISTINCT c."_id" AS "_id", c."{cad}" AS "cadastralDesignation", '
        'c."DdE", c."DdN", d."DeaId", d."Std", d."DeaDate", d."DeaAmount" '
        + transaction_scope(bounds, kind)
        + f'ORDER BY d."DeaDate" DESC, c."_id" LIMIT {limit + 1}'
    )


_TRANSACTION_FIELDS = (
    ("_id", "id"),
    ("DeaId", "transactionId"),
    ("Std", "address"),
    ("DeaDate", "transactionDate"),
    ("DeaAmount", "transactionAmount"),
    ("cadastralDesignation", "cadastralDesignation"),
)


def _transaction_collection(records, bounds, limit, kind):
    features = []
    west, south, east, north = bounds
    for row in records[:limit]:
        if not isinstance(row, dict):
            continue
        try:
            lng, lat = float(row.get("DdE")), float(row.get("DdN"))
        except (TypeError, ValueError):
            continue
        if not (west <= lng <= east and south <= lat <= north and _in_latvia(lng, lat)):
            continue
        props = {"title": _TRANSACTIONS[kind][4]}
        for field, target in _TRANSACTION_FIELDS:
            value = row.get(field)
            if isinstance(value, (str, int, float)) and not isinstance(value, bool):
                props[target] = str(value).strip()[:500]
        props["id"] = f"{row.get('DeaId')}-{row.get('_id')}"
        props["amountScope"] = (
            "Visa darījuma summa; darījumā var būt vairāki objekti vai domājamās daļas."
        )
        features.append(
            {
                "type": "Feature",
                "id": f"{row.get('DeaId')}-{row.get('_id')}",
                "geometry": {"type": "Point", "coordinates": [lng, lat]},
                "properties": props,
            }
        )
    return {
        "type": "FeatureCollection",
        "features": features,
        "limited": len(records) > limit,
        "limit": limit,
        "source": {
            "name": "VZD",
            "url": "https://data.gov.lv/dati/dataset/" + _TRANSACTIONS[kind][3],
            "licence": "CC-BY-4.0",
            "fetchedAt": datetime.now(UTC).isoformat(),
            "note": "Reģistrēti pirkuma darījumi; objekta centroīds. Summa attiecas uz visu darījumu.",
        },
    }


def fetch_sql(query, limit, timeout=8):
    request = Request(
        _ENDPOINT + "?" + urlencode({"sql": query}),
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
    )
    with HTTP.open(request, timeout=timeout) as response:
        raw = response.read(_MAX_BYTES + 1)
    if len(raw) > _MAX_BYTES:
        raise ValueError("Oversized source response")
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("success") is not True:
        raise ValueError("Invalid source response")
    records = data.get("result", {}).get("records")
    if not isinstance(records, list) or len(records) > limit:
        raise ValueError("Invalid source records")
    return records


def _fetch(bounds, limit, kind="newBuildings"):
    return fetch_sql(_query(bounds, limit, kind), limit + 1)


# Two fixed national grids keep both remote work and payloads bounded. Aggregates
# represent source objects, not unique sales: a sale can contain several objects.
_LATVIA = LATVIA_LNGLAT
_OVERVIEW_MAX = 5000
_OVERVIEW_TTL = 3600
_OVERVIEW_LOCKS = {kind: threading.Lock() for kind in ("newBuildings", *_KINDS, *_TRANSACTIONS)}


def _overview_grid(zoom):
    return (0.25, 0.15) if zoom < 8 else (0.1, 0.06)


def _overview_query(kind, grid):
    dx, dy = grid
    if kind in _TRANSACTIONS:
        objects = (
            'SELECT DISTINCT c."_id", c."DdE"::numeric AS lng, c."DdN"::numeric AS lat '
            + transaction_scope(_LATVIA, kind)
        )
    else:
        resource = _RESOURCE if kind == "newBuildings" else _OBJECT_RESOURCE
        condition = (
            "" if kind == "newBuildings" else f" AND \"Buvniecibas_veids\" = '{_KINDS[kind]}'"
        )
        objects = (
            f'SELECT "{_LNG}" AS lng, "{_LAT}" AS lat FROM "{resource}" '
            f'WHERE "{_LNG}" BETWEEN 20.9 AND 28.3 AND "{_LAT}" BETWEEN 55.6 AND 58.15{condition}'
        )
    return (
        f"SELECT floor(lng / {dx}) AS x, floor(lat / {dy}) AS y, count(*) AS count "
        f"FROM ({objects}) objects GROUP BY 1, 2 ORDER BY 1, 2 LIMIT {_OVERVIEW_MAX + 1}"
    )


def _overview_collection(records, kind, grid):
    if len(records) > _OVERVIEW_MAX:
        raise ValueError("Incomplete overview")
    dx, dy = grid
    result = feature_collection([], _LATVIA, 500, kind)
    seen = set()
    total = 0
    for row in records:
        try:
            x, y, count = (int(row[key]) for key in ("x", "y", "count"))
            if any(
                isinstance(row[key], bool) or float(row[key]) != val
                for key, val in (("x", x), ("y", y), ("count", count))
            ):
                raise ValueError
        except (ValueError, TypeError, KeyError, OverflowError):
            raise ValueError("Invalid aggregate") from None
        west, south = round(x * dx, 8), round(y * dy, 8)
        east, north = round(west + dx, 8), round(south + dy, 8)
        if (
            count <= 0
            or count > 100_000_000
            or (x, y) in seen
            or east < 20.9
            or west > 28.3
            or north < 55.6
            or south > 58.15
        ):
            raise ValueError("Invalid aggregate")
        seen.add((x, y))
        total += count
        result["features"].append(
            {
                "type": "Feature",
                "id": f"overview:{x}:{y}",
                "geometry": {
                    "type": "Point",
                    "coordinates": [round(west + dx / 2, 8), round(south + dy / 2, 8)],
                },
                "properties": {
                    "cluster": True,
                    "point_count": count,
                    "count": count,
                    "title": f"{count} objekti",
                    "expansionZoom": 12,
                    "cellWest": west,
                    "cellSouth": south,
                    "cellEast": east,
                    "cellNorth": north,
                },
            }
        )
    result.update(
        mode="overview", aggregates=True, total=total, countScope="objects", limit=_OVERVIEW_MAX
    )
    result["source"]["note"] += (
        " Pārskatā apkopoti objekti režģa šūnās visā Latvijā; punkts rāda šūnas centru, nevis objekta adresi."
    )
    return result


def feature_collection(records, bounds, limit, kind="newBuildings"):
    if kind in _TRANSACTIONS:
        return _transaction_collection(records, bounds, limit, kind)
    features = []
    west, south, east, north = bounds
    for row in records[:limit]:
        if not isinstance(row, dict):
            continue
        lng, lat = row.get(_LNG), row.get(_LAT)
        if (
            isinstance(lng, bool)
            or isinstance(lat, bool)
            or not isinstance(lng, (float, int))
            or not isinstance(lat, (float, int))
            or not (west <= lng <= east and south <= lat <= north)
            or not _in_latvia(lng, lat)
        ):
            continue
        props = {}
        for source, target in _FIELDS.items():
            value = row.get(source)
            if isinstance(value, (str, int, float)) and not isinstance(value, bool):
                text = str(value).strip()[:500]
                if text and text != "-":
                    props[target] = text
        if kind in _KINDS:
            props["constructionType"] = _KINDS[kind]
        props.setdefault("title", "Būvniecības lieta")
        features.append(
            {
                "type": "Feature",
                "id": str(row.get("_id", len(features))),
                "geometry": {"type": "Point", "coordinates": [lng, lat]},
                "properties": props,
            }
        )
    return {
        "type": "FeatureCollection",
        "features": features,
        "limited": len(records) > limit,
        "limit": limit,
        "source": {
            "name": "BIS / BVKB",
            "url": _SOURCE if kind == "newBuildings" else _OBJECT_SOURCE,
            "licence": "CC0-1.0",
            "fetchedAt": datetime.now(UTC).isoformat(),
            "note": "Būvniecības lietas; dati neapliecina pašreiz notiekošus būvdarbus.",
        },
    }


def _snapshot_pages(kind):
    """Keyset pages preserve all rows sharing a source-coordinate identity."""
    after = 0
    page_size = 2000
    deadline = time.monotonic() + 1200
    for _ in range(1500):
        if time.monotonic() > deadline:
            raise TimeoutError("Snapshot import deadline exceeded")
        query = _query(_LATVIA, page_size - 1, kind)
        identity = 'c."_id"' if kind in _TRANSACTIONS else '"_id"'
        query = query.replace("WHERE ", f"WHERE {identity} > {after} AND ", 1)
        query = query.replace('ORDER BY d."DeaDate" DESC, c."_id"', 'ORDER BY c."_id"')
        records = fetch_sql(query, page_size, timeout=20)
        if not records:
            return
        last = max(int(row["_id"]) for row in records)
        if len(records) == page_size:
            # A joined coordinate can occur more than once. Re-read the final
            # identity in the next page rather than cutting through its matches.
            records = [row for row in records if int(row["_id"]) < last]
            if not records:
                raise ValueError("Too many matches for one source identity")
        yield feature_collection(records, _LATVIA, len(records), kind)["features"]
        if len(records) < page_size and last == max(int(row["_id"]) for row in records):
            return
        cursor = max(int(row["_id"]) for row in records)
        if cursor <= after:
            raise ValueError("Non-advancing source cursor")
        after = cursor
    raise ValueError("Snapshot page budget exceeded")


def build_property_snapshot(kind):
    from . import index as realestate_index

    source = feature_collection([], _LATVIA, 500, kind)["source"]
    return realestate_index.publish(kind, _snapshot_pages(kind), source)


def _snapshot_result(kind, bounds, limit, zoom):
    from . import index as realestate_index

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
    if east < 20.9 or west > 28.3 or north < 55.6 or south > 58.15:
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
        return _load_layer(key, kind, bounds, limit, grid, overview)
    finally:
        if overview_lock:
            overview_lock.release()


def _load_layer(key, kind, bounds, limit, grid, overview):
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
        records = fetch_sql(_overview_query(kind, grid), _OVERVIEW_MAX + 1, timeout=20)
        return _overview_collection(records, kind, grid)
    result = feature_collection(_fetch(bounds, limit, kind), bounds, limit, kind)
    result["mode"] = "detail"
    return result


# Certificate CSV has no CKAN datastore. Fetch once lazily, retaining an index of
# public building facts only; raw rows, addresses and expert names are discarded.
_ENERGY_RESOURCE = "212c0946-a06e-4c2c-8112-833b2969b44b"
_ENERGY_PACKAGE = "075498f5-0136-47d7-af86-0066acb0264c"
_ENERGY_SOURCE = "https://data.gov.lv/dati/dataset/bis_ygdi8jmgg-bneuijz7wiwq"
_ENERGY_INDEX = None
_ENERGY_EXPIRES = 0.0
_ENERGY_LOAD_LOCK = threading.Lock()
_ENERGY_MAX_BYTES = 48 * 1024 * 1024
_ENERGY_MAX_ROWS = 150_000
_ENERGY_FIELDS = {
    "Dokumenta_numurs": "documentNumber",
    "Dokumenta_veids": "documentType",
    "Statuss": "sourceStatus",
    "Izdosanas_datums": "issuedAt",
    "Deriguma_termins": "expiresAt",
    "Ekas_energoefektivitates_klase": "energyClass",
    "Novertejuma_veids": "assessmentType",
    "Energija_apkurei_kwh_m_2_gada": "heatingKwhM2Year",
}


def _energy_download_url():
    url = "https://data.gov.lv/dati/api/3/action/resource_show?" + urlencode(
        {"id": _ENERGY_RESOURCE}
    )
    with HTTP.open(Request(url, headers={"Accept": "application/json"}), timeout=8) as response:
        raw = response.read(64 * 1024 + 1)
    if len(raw) > 64 * 1024:
        raise ValueError("Oversized metadata")
    metadata = json.loads(raw)
    if metadata.get("success") is not True:
        raise ValueError("Invalid metadata")
    resource = metadata.get("result", {})
    if resource.get("id") != _ENERGY_RESOURCE or resource.get("package_id") != _ENERGY_PACKAGE:
        raise ValueError("Unexpected resource identity")
    parsed = urlsplit(resource.get("url", ""))
    expected = f"/dati/dataset/{_ENERGY_PACKAGE}/resource/{_ENERGY_RESOURCE}/download/"
    filename = parsed.path.removeprefix(expected)
    if (
        parsed.scheme != "https"
        or parsed.netloc != "data.gov.lv"
        or parsed.query
        or parsed.fragment
        or not parsed.path.startswith(expected)
        or not re.fullmatch(r"eku[-_]energosertifikati[-_][0-9._-]+\.csv", filename)
    ):
        raise ValueError("Unexpected download URL")
    return resource["url"], resource.get("last_modified")


def _parse_energy_csv(stream):
    reader = csv.DictReader(stream)
    required = {*_ENERGY_FIELDS, "Objektu_identificejosie_kadastra_apzimejumi"}
    if not reader.fieldnames or not required.issubset(reader.fieldnames):
        raise ValueError("Unexpected certificate schema")
    index = {}
    retained_bytes = 0
    for row_count, row in enumerate(reader, start=1):
        if row_count > _ENERGY_MAX_ROWS:
            raise ValueError("Certificate row cap exceeded")
        # Land-unit and room-group IDs must never silently match a whole building.
        listed = (row.get("Objektu_identificejosie_kadastra_apzimejumi") or "").split(";")
        identities = {value.strip() for value in listed if re.fullmatch(r"\d{14}", value.strip())}
        if not identities:
            continue
        facts = {
            target: (row.get(source) or "").strip()[:250]
            for source, target in _ENERGY_FIELDS.items()
        }
        if not facts["documentNumber"]:
            continue
        # Key by document + assessment: different assessments must not be merged
        # into an invented single rating for a building or certificate.
        key = (facts["documentNumber"], facts["assessmentType"])
        for identity in identities:
            entry = index.setdefault(identity, {})
            if key not in entry:
                retained_bytes += len(json.dumps(facts, ensure_ascii=False).encode("utf-8"))
                if retained_bytes > 32 * 1024 * 1024 or len(index) > 100_000:
                    raise ValueError("Certificate index cap exceeded")
                entry[key] = facts

    def newest_first(records):
        return sorted(
            records.values(),
            key=lambda item: (item["issuedAt"], item["documentNumber"]),
            reverse=True,
        )

    return {identity: newest_first(records) for identity, records in index.items()}


def _load_energy_index():
    url, modified = _energy_download_url()
    deadline = time.monotonic() + 30

    class BoundedStream(RawIOBase):
        def __init__(self, raw):
            self.raw = raw
            self.count = 0

        def readable(self):
            return True

        def readinto(self, buffer):
            if time.monotonic() > deadline:
                raise TimeoutError("Certificate download deadline exceeded")
            data = self.raw.read(min(len(buffer), 64 * 1024))
            self.count += len(data)
            if self.count > _ENERGY_MAX_BYTES:
                raise ValueError("Certificate download cap exceeded")
            buffer[: len(data)] = data
            return len(data)

    request = Request(url, headers={"Accept": "text/csv", "User-Agent": USER_AGENT})
    with (
        HTTP.open(request, timeout=8) as response,
        TextIOWrapper(
            BufferedReader(BoundedStream(response)), encoding="utf-8-sig", newline=""
        ) as text,
    ):
        index = _parse_energy_csv(text)
    return {
        "buildings": index,
        "fetchedAt": datetime.now(UTC).isoformat(),
        "sourceModifiedAt": modified,
    }


def _energy_index():
    global _ENERGY_INDEX, _ENERGY_EXPIRES
    if _ENERGY_INDEX is not None and time.monotonic() < _ENERGY_EXPIRES:
        return _ENERGY_INDEX
    if not _ENERGY_LOAD_LOCK.acquire(timeout=15):
        raise HTTPException(503, "Energosertifikātu dati tiek ielādēti. Mēģiniet vēlreiz.")
    try:
        if _ENERGY_INDEX is None or time.monotonic() >= _ENERGY_EXPIRES:
            loaded = _load_energy_index()
            _ENERGY_INDEX = loaded
            _ENERGY_EXPIRES = time.monotonic() + 24 * 60 * 60
        return _ENERGY_INDEX
    finally:
        _ENERGY_LOAD_LOCK.release()


def _energy_validity(record, today):
    try:
        expiry = date.fromisoformat(record["expiresAt"][:10])
    except (ValueError, TypeError, KeyError):
        expiry = None
    if expiry is not None and expiry < today:
        return "expired"
    if record.get("sourceStatus", "").casefold() != "ir spēkā":
        return "notCurrent"
    if expiry is None:
        return "unknown"
    return "current"


@router.get("/api/v1/map/property-layers/building-energy/{designation}")
def building_energy(designation: str):
    if not re.fullmatch(r"\d{14}", designation):
        raise HTTPException(400, "Norādiet precīzu būves kadastra apzīmējumu.")
    try:
        loaded = _energy_index()
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 - any upstream failure becomes an error response
        raise HTTPException(
            502, "Energosertifikātu dati šobrīd nav pieejami. Mēģiniet vēlreiz."
        ) from None
    records = loaded["buildings"].get(designation, [])
    today = date.today()
    items = [{**record, "validity": _energy_validity(record, today)} for record in records[:5]]
    return {
        "designation": designation,
        "items": items,
        "total": len(records),
        "limited": len(records) > 5,
        "source": {
            "name": "BIS / BVKB",
            "url": _ENERGY_SOURCE,
            "licence": "CC0-1.0",
            "fetchedAt": loaded["fetchedAt"],
            "modifiedAt": loaded["sourceModifiedAt"],
            "note": "Precīza būves kadastra apzīmējuma sakritība; neatrasts ieraksts neapliecina sertifikāta neesību.",
        },
    }
