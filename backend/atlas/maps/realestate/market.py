"""Comparable *registered sale* context, never a subject-property appraisal.

Fixed VZD tables, exact joins, whole ownership and single-object tests, unique
sale IDs, exact geographic radius, current-date bounds. Statistics are suppressed
for truncated samples. Price-per-m² always uses the area sold in that transaction.
"""

import math
import re
import statistics
import threading
import time
from collections import OrderedDict
from datetime import UTC, date, datetime
from typing import Literal
from urllib.parse import urlencode
from urllib.request import Request

from fastapi import APIRouter, HTTPException, Query, Response

from ...core.crawler import USER_AGENT
from .property_source import HTTP, fetch_sql, transaction_scope

router = APIRouter(prefix="/api/v1/map", tags=["map"])
MARKET_RESOURCES = {
    "land": (
        "landTransactions",
        "a6ea0267-06b6-4f76-93dd-df54d13b5f95",
        "darijumi-ar-zemes-vienibam",
    ),
    "house": (
        "houseTransactions",
        "1f84c7ed-be5f-4e53-a939-fcc9ea75f008",
        "darijumi-ar-zemes-vienibam-un-buvem",
    ),
    "apartment": (
        "apartmentTransactions",
        "ee3a262f-dfc2-4e87-b74b-440629ee1e31",
        "darijumi-ar-telpu-grupam",
    ),
}
_RADIUS = 1000
_LIMIT = 2000
_CACHE = OrderedDict()
_LOCK = threading.Lock()
_WORKERS = threading.BoundedSemaphore(3)
_META = {}


def positive(value):
    try:
        if isinstance(value, bool):
            return None
        number = float(value)
        return number if math.isfinite(number) and number > 0 else None
    except (ValueError, TypeError, OverflowError):
        return None


def whole_ratio(numerator, denominator):
    n, d = positive(numerator), positive(denominator)
    return n is not None and n == d


def _distance(lng, lat, x, y):
    a, b = math.radians(lat), math.radians(y)
    h = (
        math.sin((b - a) / 2) ** 2
        + math.cos(a) * math.cos(b) * math.sin(math.radians(x - lng) / 2) ** 2
    )
    return 6371008.8 * 2 * math.asin(math.sqrt(min(1, max(0, h))))


def window_start(today):
    try:
        return today.replace(year=today.year - 3)
    except ValueError:
        return today.replace(year=today.year - 3, day=28)


def _query(lng, lat, kind, use_code, today):
    dy = _RADIUS / 110574
    dx = _RADIUS / (111320 * math.cos(math.radians(lat)))
    bounds = (lng - dx, lat - dy, lng + dx, lat + dy)
    layer, _, _ = MARKET_RESOURCES[kind]
    cad = {"land": "ParCadNr", "house": "BuiCadNr", "apartment": "PregCadNr"}[kind]
    common = ["DeaId", "Std", "DeaDate", "DeaAmount"]
    extra = {
        "land": [
            "ParCount",
            "ParCadNrList",
            "ParShareParts",
            "ParNrOfShares",
            "ParTotalArea",
            "PurCode",
        ],
        "house": [
            "ParCount",
            "ParShareParts",
            "ParNrOfShares",
            "ParTotalArea",
            "BuiCount",
            "BuiShareParts",
            "BuiNrOfShares",
            "BuiTotalArea",
            "BuiUtCode",
        ],
        "apartment": [
            "FlatCount",
            "PregCount",
            "PregShareParts",
            "PregNrOfShares",
            "PregTotalArea",
            "FlatTotalArea",
        ],
    }[kind]
    fields = ", ".join('d."' + name + '"' for name in common + extra)
    scope = transaction_scope(bounds, layer)
    # All identifiers and operators are fixed. Caller values are constrained numerics.
    condition = f" AND d.\"DeaDate\" >= '{window_start(today).isoformat()}' AND d.\"DeaDate\" < '{today.isoformat()}'::date + interval '1 day'"
    if kind == "land" and use_code:
        condition += f" AND d.\"PurCode\" = '{use_code}'"
    if kind == "house":
        condition += ' AND d."BuiUtCode" = 1110'
    return f'SELECT c."{cad}" AS "reference", c."DdE", c."DdN", {fields} {scope}{condition} ORDER BY d."DeaDate" DESC, d."DeaId" LIMIT {_LIMIT + 1}'


def _position(row):
    """Sale coordinates inside Latvia; ValueError/TypeError when unusable."""
    x, y = float(row.get("DdE")), float(row.get("DdN"))
    if not all(math.isfinite(n) for n in (x, y)) or not 20.9 <= x <= 28.3 or not 55.6 <= y <= 58.15:
        raise ValueError
    return x, y


def _land_terms(row, ref, use_code):
    eligible = (
        row.get("ParCount") == 1
        and str(row.get("ParCadNrList", "")).replace(" ", "") == ref
        and whole_ratio(row.get("ParShareParts"), row.get("ParNrOfShares"))
    )
    eligible = eligible and (not use_code or row.get("PurCode") == use_code)
    return eligible, positive(row.get("ParTotalArea"))


def _house_terms(row, ref, use_code):
    eligible = (
        row.get("BuiCount") == 1
        and row.get("ParCount") == 1
        and row.get("BuiUtCode") == 1110
        and whole_ratio(row.get("BuiShareParts"), row.get("BuiNrOfShares"))
        and whole_ratio(row.get("ParShareParts"), row.get("ParNrOfShares"))
    )
    return eligible, positive(row.get("BuiTotalArea"))


def _apartment_terms(row, ref, use_code):
    # Apartment ownership in shared land/building is normal; the apartment
    # itself must be sold whole. On a flat deal PregCount counts the extra non-flat
    # premises groups sold with it (garage, storage), so it must be 0.
    eligible = (
        row.get("FlatCount") == 1
        and row.get("PregCount") == 0
        and whole_ratio(row.get("PregShareParts"), row.get("PregNrOfShares"))
    )
    return eligible, positive(row.get("FlatTotalArea"))


# Whole-ownership/single-object test and the sold area, per transaction kind.
_TERMS = {"land": _land_terms, "house": _house_terms}
_REFERENCES = {"land": r"\d{11}", "house": r"\d{14}"}


def _comparable(row, lng, lat, kind, use_code, start, today):
    """Return (sale, None) for a comparable sale, else (None, exclusion reason)."""
    try:
        x, y = _position(row)
        distance = _distance(lng, lat, x, y)
        sold = date.fromisoformat(str(row.get("DeaDate", ""))[:10])
    except (ValueError, TypeError):
        return None, "invalid"
    if distance > _RADIUS:
        return None, "outsideRadius"
    if not start <= sold <= today:
        return None, "invalid"
    amount = positive(row.get("DeaAmount"))
    ref = str(row.get("reference", "")).strip()
    ident = str(row.get("DeaId", ""))
    if not amount or not ident.isdigit() or not re.fullmatch(_REFERENCES.get(kind, r"\d{17}"), ref):
        return None, "invalid"
    eligible, area = _TERMS.get(kind, _apartment_terms)(row, ref, use_code)
    if not eligible or area is None:
        return None, "ownershipOrBundle"
    sale = {
        "id": ident,
        "reference": ref,
        "address": str(row.get("Std", "")).strip()[:300],
        "date": sold.isoformat(),
        "amount": round(amount, 2),
        "areaM2": area,
        "priceM2": round(amount / area, 2),
        "distanceM": round(distance),
        "lng": x,
        "lat": y,
    }
    return sale, None


def _unique_sales(rows, lng, lat, kind, use_code, start, today, excluded):
    """Comparable sales by deal ID; a deal whose repeated rows disagree is dropped."""
    sales = {}
    conflicts = set()
    for row in rows:
        sale, reason = _comparable(row, lng, lat, kind, use_code, start, today)
        if reason:
            excluded[reason] += 1
            continue
        ident = sale["id"]
        if ident not in sales:
            sales[ident] = sale
            continue
        excluded["duplicateRows"] += 1
        old = sales[ident]
        if any(old[k] != sale[k] for k in ("reference", "amount", "areaM2", "date")):
            conflicts.add(ident)
    for ident in conflicts:
        sales.pop(ident, None)
    return sales


def _percentile(prices, p):
    position = (len(prices) - 1) * p
    low = math.floor(position)
    return round(
        prices[low] + (prices[min(low + 1, len(prices) - 1)] - prices[low]) * (position - low), 2
    )


def _sample_statistics(items, limited):
    if len(items) < 5 or limited:
        return None
    prices = sorted(x["priceM2"] for x in items)
    # Interpolated observed quartiles describe sample variation, not a property
    # confidence interval or predicted sale price.
    return {
        "medianPriceM2": round(statistics.median(prices), 2),
        "middleHalfLowM2": _percentile(prices, 0.25),
        "middleHalfHighM2": _percentile(prices, 0.75),
        "medianAmount": round(statistics.median(x["amount"] for x in items), 2),
    }


def _annual(items, limited):
    if limited:
        return []
    annual = []
    for year in sorted({int(x["date"][:4]) for x in items}):
        group = [x["priceM2"] for x in items if x["date"].startswith(str(year))]
        annual.append(
            {
                "year": year,
                "count": len(group),
                "medianPriceM2": round(statistics.median(group), 2) if len(group) >= 5 else None,
            }
        )
    return annual


def summarize(records, lng, lat, kind, use_code, today, source):
    start = window_start(today)
    limited = len(records) > _LIMIT
    excluded = {"outsideRadius": 0, "invalid": 0, "ownershipOrBundle": 0, "duplicateRows": 0}
    sales = _unique_sales(records[:_LIMIT], lng, lat, kind, use_code, start, today, excluded)
    items = sorted(sales.values(), key=lambda s: (s["date"], s["id"]), reverse=True)
    return {
        "kind": kind,
        "useCode": use_code,
        "radiusM": _RADIUS,
        "period": {"from": start.isoformat(), "to": today.isoformat()},
        "count": len(items),
        "limited": limited,
        "statistics": _sample_statistics(items, limited),
        "annual": _annual(items, limited),
        "items": items[:12],
        "source": source,
        "excluded": excluded,
        "method": {
            "minimumSample": 5,
            "wholeOwnershipOnly": True,
            "singleObjectOnly": True,
            "subjectValuation": False,
            "note": "Reģistrēti pirkumi 1 km rādiusā; pilnas īpašumtiesības. Zemei viens zemesgabals, mājām viena māja ar vienu zemesgabalu, dzīvokļiem viens dzīvoklis. Mediāna nav izvēlētā īpašuma vērtējums.",
        },
    }


def market_source(kind):
    with _LOCK:
        cached = _META.get(kind)
        if cached and cached[0] > time.monotonic():
            return cached[1]
    _, rid, dataset = MARKET_RESOURCES[kind]
    request = Request(
        "https://data.gov.lv/dati/api/3/action/resource_show?" + urlencode({"id": rid}),
        headers={"User-Agent": USER_AGENT},
    )
    import json

    with HTTP.open(request, timeout=8) as response:
        raw = response.read(128 * 1024 + 1)
    if len(raw) > 128 * 1024:
        raise ValueError("Oversized metadata")
    body = json.loads(raw)
    if body.get("success") is not True or body["result"].get("id") != rid:
        raise ValueError("Invalid source metadata")
    data = body["result"]
    source = {
        "name": "VZD reģistrētie darījumi",
        "url": "https://data.gov.lv/dati/dataset/" + dataset,
        "licence": "CC-BY-4.0",
        "modifiedAt": data.get("last_modified"),
        "fetchedAt": datetime.now(UTC).isoformat(),
    }
    with _LOCK:
        _META[kind] = (time.monotonic() + 3600, source)
    return source


def market(lng, lat, kind, use_code=""):
    today = date.today()
    key = (round(lng, 7), round(lat, 7), kind, use_code, today)
    with _LOCK:
        prior = _CACHE.get(key)
        if prior and prior[0] > time.monotonic():
            _CACHE.move_to_end(key)
            return prior[1]
    if not _WORKERS.acquire(timeout=1):
        raise HTTPException(503, "Darījumu avots ir aizņemts.")
    try:
        records = fetch_sql(_query(lng, lat, kind, use_code, today), _LIMIT + 1, timeout=12)
        source = {**market_source(kind), "fetchedAt": datetime.now(UTC).isoformat()}
        result = summarize(records, lng, lat, kind, use_code, today, source)
    except Exception:  # noqa: BLE001 - any upstream failure becomes an error response
        raise HTTPException(502, "VZD darījumu avots šobrīd nav pieejams.") from None
    finally:
        _WORKERS.release()
    with _LOCK:
        _CACHE[key] = (time.monotonic() + 900, result)
        while len(_CACHE) > 64:
            _CACHE.popitem(last=False)
    return result


@router.get("/market-context")
def get_market(
    response: Response,
    lng: float = Query(..., ge=20.9, le=28.3, allow_inf_nan=False),
    lat: float = Query(..., ge=55.6, le=58.15, allow_inf_nan=False),
    kind: Literal["land", "house", "apartment"] = "land",
    useCode: str = Query("", pattern=r"^\d{0,4}$"),
):
    if useCode and not re.fullmatch(r"\d{4}", useCode):
        raise HTTPException(400, "Nederīgs lietošanas mērķis.")
    response.headers["Cache-Control"] = "public, max-age=900"
    return market(lng, lat, kind, useCode)
