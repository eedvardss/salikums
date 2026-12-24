"""Resolve a company's official UR address code against the local VZD snapshot.

Address equality establishes registered co-location only. No ownership facts or
coordinates are inferred from company names, address text or nearby objects.
"""

import json
import math
import re
import time
from collections import OrderedDict
from copy import deepcopy
from datetime import UTC, date, datetime
from threading import Lock
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from fastapi import HTTPException
from sqlalchemy import text

from ..core.crawler import USER_AGENT
from ..core.db import engine
from ..core.registration_numbers import COMPANY_NUMBER

DATASET_ID = "6b06a7e8-dedf-4705-a47b-2a7c51177473"
BUILDING_RESOURCE = "a510737a-18ce-400f-ad4b-04fce5228272"
PREMISES_RESOURCE = "b83be373-f444-4f50-9b98-28741845325e"
DATASET_URL = "https://data.gov.lv/dati/dataset/varis-atvertie-dati"
API_URL = "https://data.gov.lv/dati/api/3/action/"
MAX_COMPANY_OFFSET = 100_000
MAX_CACHE_ENTRIES = 512
CACHE_SECONDS = 600
FAILURE_CACHE_SECONDS = 30
_cache = OrderedDict()
_cache_lock = Lock()
_source_cache = None
_source_lock = Lock()


class AddressSourceUnavailable(Exception):
    """A transport, licence or schema failure; never a negative address fact."""


def utc_now_iso():
    return datetime.now(UTC).isoformat()


def source_reference(observed_at=None):
    return {
        "publisher": "Valsts zemes dienests",
        "url": DATASET_URL,
        "licence": "CC BY 4.0",
        "licence_url": "https://creativecommons.org/licenses/by/4.0/",
        "observed_at": observed_at,
    }


def read_source_json(url):
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=4) as response:
        payload = response.read(512_001)
    if len(payload) > 512_000:
        raise AddressSourceUnavailable("Oversized source response")
    return json.loads(payload)


def source_action(action, params, reader):
    payload = reader(API_URL + action + "?" + urlencode(params))
    if not isinstance(payload, dict) or payload.get("success") is not True:
        raise AddressSourceUnavailable("Source action failed")
    result = payload.get("result")
    if not isinstance(result, dict):
        raise AddressSourceUnavailable("Changed source schema")
    return result


def verify_source(reader, use_cache):
    global _source_cache
    now = time.monotonic()
    if use_cache:
        with _source_lock:
            if _source_cache and _source_cache[0] > now:
                return
    metadata = source_action("package_show", {"id": DATASET_ID}, reader)
    if metadata.get("license_id") != "CC-BY-4.0":
        raise AddressSourceUnavailable("Unverified source licence")
    resources = metadata.get("resources")
    if not isinstance(resources, list):
        raise AddressSourceUnavailable("Changed source catalogue")
    ids = {r.get("id") for r in resources if isinstance(r, dict)}
    if not {BUILDING_RESOURCE, PREMISES_RESOURCE} <= ids:
        raise AddressSourceUnavailable("Source resources changed")
    if use_cache:
        with _source_lock:
            _source_cache = (now + 3600, True)


def parse_address_code(value):
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None
    value = str(value)
    return value if re.fullmatch(r"[0-9]{9}", value) else None


def _record(resource, code, reader):
    result = source_action(
        "datastore_search",
        {
            "resource_id": resource,
            "filters": json.dumps({"KODS": code}),
            "limit": 2,
        },
        reader,
    )
    return _validated_record(result.get("records"), result.get("total"), resource, code)


def _validated_record(rows, total, resource, code):
    _check_lookup_shape(rows, total)
    if total == 0:
        return None, "not_found"
    if total != 1:
        return None, "ambiguous"
    row = rows[0]
    if not {"KODS", "TIPS_CD", "STATUSS", "STD"} <= row.keys():
        raise AddressSourceUnavailable("Changed address schema")
    problem = _row_problem(row, resource, code)
    return (None, problem) if problem else (row, None)


def _check_lookup_shape(rows, total):
    if (
        not isinstance(rows, list)
        or isinstance(total, bool)
        or not isinstance(total, int)
        or total < 0
        or len(rows) != min(total, 2)
        or any(not isinstance(row, dict) for row in rows)
    ):
        raise AddressSourceUnavailable("Changed lookup schema")


def _row_problem(row, resource, code):
    """Why a single matched register row cannot be shown, or None when it can."""
    if parse_address_code(row["KODS"]) != code:
        return "different_code"
    expected_type = "108" if resource == BUILDING_RESOURCE else "109"
    if str(row["TIPS_CD"]) != expected_type:
        return "different_type"
    if row["STATUSS"] != "EKS" or row.get("DAT_BEIG") not in (None, ""):
        return "inactive"
    if not isinstance(row["STD"], str) or not row["STD"].strip():
        return "missing_label"
    return None


def public_address(row):
    updated = row.get("DAT_MOD")
    try:
        updated = (
            date.fromisoformat(str(updated)[:10].replace(".", "-")).isoformat() if updated else None
        )
    except ValueError:
        updated = None
    return {
        "code": parse_address_code(row["KODS"]),
        "label": row["STD"].strip(),
        "type": "premises" if str(row["TIPS_CD"]) == "109" else "building_or_land_address",
        "status": row["STATUSS"],
        "updated_at": updated,
    }


def address_point(row, precision):
    try:
        latitude, longitude = float(row["DD_N"]), float(row["DD_E"])
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    # The publisher's register covers Latvia. This broad envelope also catches
    # swapped projected coordinates and longitude/latitude ordering mistakes.
    if not (
        math.isfinite(latitude)
        and math.isfinite(longitude)
        and 55 <= latitude <= 59
        and 20 <= longitude <= 29
    ):
        return None
    return {
        "latitude": latitude,
        "longitude": longitude,
        "address_code": parse_address_code(row["KODS"]),
        "precision": precision,
    }


def resolve_address(address_code, *, read_json=None):
    """Resolve an exact address code, optionally following its explicit parent.

    Production reads only the durable local snapshot. An injected source reader
    keeps adapter tests independent of both local data and upstream availability.
    """
    result = {
        "status": "unresolved",
        "address": None,
        "map_point": None,
        "source": source_reference(),
        "reason": "missing_address_code",
        "notes": [],
    }
    code = parse_address_code(address_code)
    if code is None:
        result["notes"] = ["UR avotā nav derīga Valsts adrešu reģistra koda."]
        return result
    if read_json is None:
        from .register import SnapshotUnavailable, open_snapshot, records

        try:
            with open_snapshot() as (db, snapshot):
                result["source"] = {
                    **source_reference(snapshot["imported_at"]),
                    "storage": "local_snapshot",
                    "source_modified_at": min(
                        r["source_modified_at"] for r in snapshot["resources"]
                    ),
                }

                def lookup(resource, address):
                    rows = records(db, resource, address)
                    return _validated_record(rows, len(rows), resource, address)

                return _resolve_record(code, result, lookup)
        except (SnapshotUnavailable, AddressSourceUnavailable, KeyError, ValueError, TypeError):
            result.update(status="unavailable", map_point=None, reason="local_snapshot_unavailable")
            result["notes"] = ["VZD adrešu vietējā datu kopija šobrīd nav pieejama."]
            return result
    # Explicit readers are used for source-adapter tests, never visitor requests.
    result["source"] = source_reference(utc_now_iso())
    try:
        verify_source(read_json, use_cache=False)
        return _resolve_record(
            code, result, lambda resource, address: _record(resource, address, read_json)
        )
    except (AddressSourceUnavailable, OSError, ValueError, TypeError, TimeoutError):
        result.update(status="unavailable", map_point=None, reason="source_unavailable")
        result["notes"] = ["VZD adreses datus šobrīd nevar apstiprināt."]
        return result


def _resolve_record(code, result, lookup):
    row, reason = lookup(BUILDING_RESOURCE, code)
    precision = "address"
    if row is None and reason == "not_found":
        premises, reason = lookup(PREMISES_RESOURCE, code)
        if premises is not None:
            result["address"] = public_address(premises)
            parent = parse_address_code(premises.get("VKUR_CD"))
            if not parent or parent == code or str(premises.get("VKUR_TIPS")) != "108":
                result["reason"] = "invalid_parent"
                return result
            result["address"]["parent_code"] = parent
            row, reason = lookup(BUILDING_RESOURCE, parent)
            precision = "parent_building_address"
    if row is None:
        result["reason"] = reason
        return result
    if result["address"] is None:
        result["address"] = public_address(row)
    point = address_point(row, precision)
    if point is None:
        result["reason"] = "missing_or_invalid_coordinates"
        return result
    result.update(status="resolved", map_point=point, reason=None)
    if precision == "parent_building_address":
        result["notes"].append(
            "Kartes punkts rāda ēkas adresi, nevis atsevišķas telpas atrašanās vietu."
        )
    return result


def cached_address(code):
    now = time.monotonic()
    with _cache_lock:
        cached = _cache.get(code)
        if cached and cached[0] > now:
            _cache.move_to_end(code)
            return deepcopy(cached[1])
        if cached:
            del _cache[code]
    result = resolve_address(code)
    ttl = FAILURE_CACHE_SECONDS if result["status"] == "unavailable" else CACHE_SECONDS
    with _cache_lock:
        _cache[code] = (time.monotonic() + ttl, deepcopy(result))
        _cache.move_to_end(code)
        while len(_cache) > MAX_CACHE_ENTRIES:
            _cache.popitem(last=False)
    return result


def check_page(limit, offset, max_offset):
    """Raise 422 for a page of registered companies outside the published bounds."""
    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= 50
        or isinstance(offset, bool)
        or not isinstance(offset, int)
        or not 0 <= offset <= max_offset
    ):
        raise HTTPException(422, "Nederīga lapošanas izvēle.")


def _company_with_address(conn, registration_number):
    row = (
        conn.execute(
            text("""SELECT registration_number,
            coalesce(nullif(data->>'name_in_quotes',''), name) AS name,
            address, data->>'addressid' AS address_code
            FROM companies WHERE registration_number=:reg"""),
            {"reg": registration_number},
        )
        .mappings()
        .first()
    )
    if row is None:
        raise HTTPException(404, "Uzņēmums nav atrasts.")
    return {**row, "address_code": parse_address_code(row["address_code"])}


def _other_companies_at(conn, code, registration_number, limit, offset):
    """The other companies registered at the same address code, active ones first."""
    total, active, items = 0, 0, []
    if code:
        params = {"code": code, "reg": registration_number, "limit": limit, "offset": offset}
        condition = "data->>'addressid'=:code AND registration_number<>:reg"
        total, active = conn.execute(
            text(
                f"SELECT count(*), count(*) FILTER (WHERE status='active') FROM companies WHERE {condition}"
            ),
            params,
        ).one()
        rows = conn.execute(
            text(f"""SELECT registration_number,
            coalesce(nullif(data->>'name_in_quotes',''), name) AS name, status, address
            FROM companies WHERE {condition}
            ORDER BY status='active' DESC, name, registration_number LIMIT :limit OFFSET :offset"""),
            params,
        ).mappings()
        items = [dict(row) for row in rows]
    return {"items": items, "total": total, "active": active, "limit": limit, "offset": offset}


def get_company_address(registration_number, limit=10, offset=0):
    # Older register entries (e.g. mass media) keep 9-digit numbers and have addresses too.
    if not re.fullmatch(COMPANY_NUMBER, str(registration_number)):
        raise HTTPException(422, "Nederīgs uzņēmuma reģistrācijas numurs.")
    registration_number = str(registration_number)
    check_page(limit, offset, MAX_COMPANY_OFFSET)
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='4s'"))
        company = _company_with_address(conn, registration_number)
        code = company["address_code"]
        registered = _other_companies_at(conn, code, registration_number, limit, offset)
    resolved = cached_address(code) if code else resolve_address(None)
    return {
        **resolved,
        "company": company,
        "registered_companies": registered,
        "notes": [
            *resolved["notes"],
            "Juridiskā adrese norāda reģistrācijas vietu, nevis īpašumtiesības.",
        ],
    }
