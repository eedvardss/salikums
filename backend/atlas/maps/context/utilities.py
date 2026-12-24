"""Official service-area heat tariffs and dated building-level utility debts.

Provider publications are fixed, anonymous URLs. No resident or apartment debt
records are collected. Missing/ambiguous addresses never become zero debt.
The debt lists carry no reuse licence: a public deployment omits them until the
operator records the providers' permission (ATLAS_UTILITY_DEBTS_APPROVED=true).
"""

import json
import logging
import re
import threading
import time
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from decimal import Decimal
from html import unescape
from html.parser import HTMLParser
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from pypdf import PdfReader

from ...core.crawler import USER_AGENT
from ...core.paths import RUNTIME
from ...core.publication import source_approved
from ..cache import write_atomic
from ..tiles import parse_bbox
from . import tariff_areas as context_tariff_areas
from . import water_arrears
from .building_identity import building_key, normalise

router = APIRouter()
TARIFF_PAGE = "https://www.sprk.gov.lv/lv/tarifi-9"
TARIFF_DATA = (
    "https://infogram.com/siltumenergijas-apgades-pakalpojumu-tarifu-karte-1hxr4zloongo6yo"
)
RS_PAGE = "https://www.rs.lv/saturs/daudzdzivoklu-maju-ipasnieku-paradi"
RU_PAGE = "https://www.rigasudens.lv/lv/maksajumu-paradi-daudzdzivoklu-majas"
# Building debts are shown only for these providers. Rīgas ūdens is paused: its list vanished with the
# Oct/Nov 2026 site rebuild (RU_PAGE now redirects to the homepage). Its parser still reads the last
# published format; see docs/utility-data-sources.md before switching it back on.
DEBT_PROVIDERS = ("rs",)
_MAX_BYTES = 8 * 1024 * 1024
_TTL = 6 * 3600
_STALE_TTL = 24 * 3600
_RETRY_TTL = 10
_CACHE_DIR = RUNTIME / "utility-sources"
_LOG = logging.getLogger(__name__)
_PROVIDERS = {"tariffs": "SPRK", "rs": "Rīgas Siltums", "ru": "Rīgas ūdens"}
_UNAVAILABLE = {"Cache-Control": "no-store", "Retry-After": "10"}
_CACHE = {}
_LOCKS = {key: threading.Lock() for key in ("tariffs", "rs", "ru")}
_POOL = ThreadPoolExecutor(max_workers=3, thread_name_prefix="utility-source")


class _SameHostRedirect(HTTPRedirectHandler):
    """Follow a provider's own https redirect; never to another host or to plain http."""

    max_redirections = 3

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(urljoin(req.full_url, newurl))
        if target.scheme != "https" or target.hostname != urlsplit(req.full_url).hostname:
            return None  # urllib then raises the redirect itself as an HTTPError
        return super().redirect_request(req, fp, code, msg, headers, target.geturl())


_HTTP = build_opener(_SameHostRedirect())


def _fetch(url):
    host = urlsplit(url).hostname
    if urlsplit(url).scheme != "https" or host not in {
        "infogram.com",
        "www.rs.lv",
        "www.rigasudens.lv",
    }:
        raise ValueError("Unexpected source URL")
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/pdf"})
    # A single bounded retry handles transient timeouts/5xx. Access denials and
    # other 4xx are never worked around or retried; redirects are followed only
    # within the same allowlisted https host (see _SameHostRedirect).
    for attempt in range(2):
        try:
            with _HTTP.open(req, timeout=6) as response:
                raw = response.read(_MAX_BYTES + 1)
            if len(raw) > _MAX_BYTES:
                raise ValueError("Source publication too large")
            return raw
        except HTTPError as exc:
            if attempt or exc.code not in {500, 502, 503, 504}:
                raise
        except (URLError, TimeoutError, ConnectionError):
            if attempt:
                raise
        _LOG.warning("Utility source transient fetch failure; retrying once: %s", url)
        time.sleep(0.25)
    raise RuntimeError("Utility fetch did not complete")


def _now():
    return datetime.now(UTC).isoformat()


def _snapshot_age(value):
    try:
        fetched = datetime.fromisoformat(value["source"]["fetchedAt"])
        if fetched.tzinfo is None:
            return None
        age = (datetime.now(UTC) - fetched).total_seconds()
        return age if 0 <= age <= _STALE_TTL else None
    except (KeyError, TypeError, ValueError):
        return None


def _read_snapshot(key):
    path = _CACHE_DIR / f"{key}.json"
    try:
        if path.stat().st_size > _MAX_BYTES:
            return None
        envelope = json.loads(path.read_text())
        value = envelope["data"]
        source = value["source"]
        expected_url = {"tariffs": TARIFF_PAGE, "rs": RS_PAGE, "ru": RU_PAGE}[key]
        if (
            envelope.get("version") != 1
            or source.get("url") != expected_url
            or _snapshot_age(value) is None
        ):
            return None
        if key == "tariffs":
            if not isinstance(value.get("records"), list) or not 0 < len(value["records"]) <= 2000:
                return None
        elif not isinstance(value.get("snapshots"), list) or not 0 < len(value["snapshots"]) <= 3:
            return None
        return value
    except (OSError, KeyError, TypeError, ValueError):
        return None


def _write_snapshot(key, value):
    # Only successfully fetched and parsed provider publications reach this path.
    # Atomic replacement avoids partial JSON during a concurrent app restart.
    try:
        write_atomic(
            _CACHE_DIR / f"{key}.json",
            json.dumps({"version": 1, "data": value}, ensure_ascii=False),
        )
    except OSError as exc:
        _LOG.warning("Could not persist verified utility snapshot %s: %s", key, exc)


def _cached(key, loader):
    # Three provider keys only. Fresh verified disk data survive dev restarts;
    # an expired snapshot is used for at most 24h and explicitly marked stale.
    with _LOCKS[key]:
        cached = _CACHE.get(key)
        if cached and time.monotonic() < cached[0]:
            if cached[1] is None:
                raise ValueError("Source temporarily unavailable")
            return cached[1]
        previous = cached[1] if cached and cached[1] is not None else _read_snapshot(key)
        age = _snapshot_age(previous) if previous else None
        if not cached and previous and age is not None and age < _TTL:
            _CACHE[key] = (time.monotonic() + _TTL - age, previous)
            return previous
        try:
            value = loader()
        except Exception as exc:
            _LOG.warning("Utility provider %s unavailable (%s): %s", key, type(exc).__name__, exc)
            if previous and age is not None:
                value = {**previous, "source": {**previous["source"], "stale": True}}
                _CACHE[key] = (time.monotonic() + _RETRY_TTL, value)
                return value
            _CACHE[key] = (time.monotonic() + _RETRY_TTL, None)
            raise
        _write_snapshot(key, value)
        _CACHE[key] = (time.monotonic() + _TTL, value)
        return value


def _locality(value):
    return re.sub(r" (?:ciems|pilsēta)$", "", normalise(value))


def _cell(row, index):
    value = row[index] if len(row) > index else None
    return str(value.get("value", "")).strip() if isinstance(value, dict) else ""


def _safe_link(value):
    if (
        isinstance(value, str)
        and urlsplit(value).scheme in {"https", "http"}
        and len(value) <= 1000
    ):
        return value
    return None


def _publication_date(payload):
    updated = payload.get("updatedAt")
    if not isinstance(updated, str) or not re.match(r"^20\d\d-\d\d-\d\dT", updated):
        raise ValueError("Tariff publication has no date")
    return updated


def _chart_rows(payload):
    """Every candidate table row across the infographic's chart sheets."""
    entities = payload["elements"]["content"]["content"]["entities"]
    for entity in entities.values():
        sheets = entity.get("props", {}).get("chartData", {}).get("data", [])
        for rows in sheets:
            for row in rows:
                if isinstance(row, list) and len(row) >= 7:
                    yield row


def _service_point(value):
    # These coordinates represent a service area, not connected buildings.
    coords = re.fullmatch(r"\s*([0-9]+\.[0-9]+)[, ]+([0-9]+\.[0-9]+),?\s*", value)
    if not coords:
        return None
    lat, lng = map(float, coords.groups())
    if 55.5 <= lat <= 58.2 and 20.8 <= lng <= 28.4:
        return {"type": "Point", "coordinates": [lng, lat]}
    return None


def _tariff_record(row, index, updated):
    """One service-area heat tariff, or None for header/invalid rows."""
    try:
        amount = float(_cell(row, 1).replace(",", "."))
    except ValueError:
        return None
    provider, scope = _cell(row, 0), _cell(row, 6)
    if not scope.startswith("Darbības teritorija:") or not provider or not 0 < amount < 2000:
        return None
    territory = scope.split(":", 1)[1].strip()
    if len(territory) > 500:
        return None
    return {
        "id": f"heat-{index}",
        "provider": provider,
        "territory": territory,
        "tariff": amount,
        "unit": "EUR/MWh",
        "vat": "excluded" if "bez PVN" in _cell(row, 5) else "unspecified",
        "title": territory + " · " + f"{amount:.2f}".replace(".", ",") + " €/MWh",
        "sourceUpdatedAt": updated,
        "sourceUrl": TARIFF_PAGE,
        "decisionUrl": _safe_link(row[1].get("href")) if isinstance(row[1], dict) else None,
        "scope": "service-area",
        "geometry": _service_point(_cell(row, 3)),
    }


def parse_tariffs(html):
    marker = "window.infographicData="
    payload = json.JSONDecoder().raw_decode(html.split(marker, 1)[1])[0]
    updated = _publication_date(payload)
    records = []
    for row in _chart_rows(payload):
        record = _tariff_record(row, len(records), updated)
        if record is not None:
            records.append(record)
    if not records or len(records) > 2000:
        raise ValueError("No valid tariff records")
    return {
        "records": records,
        "source": {
            "name": "SPRK",
            "url": TARIFF_PAGE,
            "updatedAt": updated,
            "fetchedAt": _now(),
            "note": "Pakalpojuma teritorijas tarifs; punkts neapliecina konkrētas ēkas pieslēgumu centralizētajai apkurei.",
        },
    }


def _tariffs():
    return _cached("tariffs", lambda: parse_tariffs(_fetch(TARIFF_DATA).decode("utf-8")))


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.href = None
        self.label = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.label = []

    def handle_data(self, data):
        if self.href:
            self.label.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            self.links.append((self.href, " ".join(self.label)))
            self.href = None


def _pdf_links(html, page, provider):
    parsed = _Links()
    parsed.feed(html)
    links = []
    for href, label in parsed.links:
        url = urljoin(page, unescape(href))
        path = urlsplit(url)
        if (
            path.scheme != "https"
            or path.hostname != urlsplit(page).hostname
            or not path.path.startswith("/sites/default/files/")
            or not path.path.lower().endswith(".pdf")
        ):
            continue
        # RS has one monthly report; RU explicitly labels debt and agreement PDFs.
        if provider == "rs" and "paradi" not in path.path.casefold():
            continue
        if provider == "ru" and not any(word in normalise(label) for word in ("parād", "vienošan")):
            continue
        if url not in [item[0] for item in links]:
            links.append(
                (url, "repayment-agreement" if "vienošan" in normalise(label) else "reported-debt")
            )
    if not links:
        raise ValueError("No current debt publication linked")
    return links[:3]


def report_date(text):
    """The balance date printed in a report's heading (never its file name)."""
    match = re.search(r"(?:uz\s*)?(\d{2})[._](\d{2})[._](20\d{2})", text[:1200])
    if not match:
        raise ValueError("Debt report has no source date")
    as_of = date(int(match[3]), int(match[2]), int(match[1]))
    if as_of > date.today():
        raise ValueError("Future debt snapshot")
    return as_of


# EUR with exactly two decimals: "1 234.56", "1 234,56" or "1234.56" (also no-break spaces).
AMOUNT = r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+[.,]\d{2}|\d+[.,]\d{2}"
DebtLine = namedtuple("DebtLine", "address key amount delayed")


def parse_amount(text):
    """'1 234,56' -> Decimal('1234.56'); anything but a EUR amount with cents raises ValueError."""
    text = text.strip()
    if not re.fullmatch(AMOUNT, text):
        raise ValueError(f"Not a EUR amount with cents: {text!r}")
    return Decimal(re.sub(r"[ \u00a0\u202f]", "", text).replace(",", "."))


def debt_line_pattern(provider, kind):
    # Require whitespace between the address and an amount with exactly cents.
    pattern = rf"\s*(.+?)\s{{2,}}({AMOUNT})"
    if provider == "ru" and kind == "repayment-agreement":
        pattern += r"(?:\s{2,}((?i:kavē)))?"
    return pattern + r"\s*"


def read_debt_line(line, provider, kind="reported-debt"):
    """The publication parser's reading of one line; None unless it is a strict data row.

    ``key`` is None when the address is not one attributable building; callers
    drop such rows and rows whose ``amount`` is zero or negative.
    """
    row = re.fullmatch(debt_line_pattern(provider, kind), line)
    if not row:
        return None
    address = row[1].strip()
    key = building_key(address, require_riga=provider == "ru")
    return DebtLine(address, key, parse_amount(row[2]), bool(row.lastindex == 3 and row[3]))


def _debt_record(parsed, source_url, provider, kind, as_of):
    """Return (building key, record) for one strict data row, or None."""
    if parsed is None or not parsed.key or parsed.amount <= 0:
        return None
    record = {
        "provider": "Rīgas Siltums" if provider == "rs" else "Rīgas ūdens",
        "kind": kind,
        "amount": float(parsed.amount),
        "currency": "EUR",
        "asOf": as_of.isoformat(),
        "address": parsed.address,
        "sourceUrl": source_url,
        "scope": "building-repayment-balance"
        if kind == "repayment-agreement"
        else "building-total",
    }
    if kind == "repayment-agreement":
        record["repaymentDelayed"] = parsed.delayed
    return parsed.key, record


def parse_debts(text, source_url, provider, kind="reported-debt"):
    as_of = report_date(text)
    records = {}
    for line in text.splitlines():
        parsed = _debt_record(
            read_debt_line(line, provider, kind), source_url, provider, kind, as_of
        )
        if parsed is None:
            continue
        key, record = parsed
        # An ambiguous duplicate is never summed or resolved by picking one.
        records[key] = None if key in records else record
    if not records:
        raise ValueError("Debt report contained no safely parsed building records")
    return {"records": records, "asOf": as_of.isoformat()}


def pdf_pages(raw, max_pages=150):
    """Every page's text, extracted with the layout mode the debt parser expects."""
    if not raw.startswith(b"%PDF"):
        raise ValueError("Expected PDF")
    reader = PdfReader(BytesIO(raw), strict=False)
    if len(reader.pages) > max_pages:
        raise ValueError("Report has too many pages")
    return [page.extract_text(extraction_mode="layout") for page in reader.pages]


def _debts(provider):
    page = RS_PAGE if provider == "rs" else RU_PAGE

    def load():
        docs = _pdf_links(_fetch(page).decode("utf-8"), page, provider)
        snapshots = []
        for url, kind in docs:
            text = "\n".join(pdf_pages(_fetch(url)))
            snapshots.append(parse_debts(text, url, provider, kind))
        return {
            "snapshots": snapshots,
            "source": {
                "name": _PROVIDERS[provider],
                "url": page,
                "fetchedAt": _now(),
                "asOf": max(s["asOf"] for s in snapshots),
            },
        }

    return _cached(provider, load)


def utilities_for_address(address):
    locality_tokens = {_locality(part) for part in address.split(",")}
    key = building_key(address, require_riga=True)
    jobs = {"tariffs": _POOL.submit(_tariffs)}
    if key and source_approved("ATLAS_UTILITY_DEBTS_APPROVED"):
        jobs.update({provider: _POOL.submit(_debts, provider) for provider in DEBT_PROVIDERS})
    tariffs, debts, sources = [], [], []
    for name, future in jobs.items():
        try:
            result = future.result(timeout=28)
        except Exception as exc:  # noqa: BLE001 - a failed refresh keeps the last good data
            _LOG.warning(
                "Utility context source %s could not complete (%s): %s",
                name,
                type(exc).__name__,
                exc,
            )
            sources.append({"name": _PROVIDERS[name], "status": "unavailable"})
            continue
        stale = bool(result["source"].get("stale"))
        sources.append({**result["source"], "status": "stale" if stale else "available"})
        if name == "tariffs":
            tariffs = [
                {**{k: v for k, v in row.items() if k != "geometry"}, "stale": stale}
                for row in result["records"]
                if _locality(row["territory"]) in locality_tokens
            ]
        else:
            for snapshot in result["snapshots"]:
                if row := snapshot["records"].get(key):
                    debts.append({**row, "stale": stale})
    # A separate, explicitly dated historical report; never mixed into the live debts above.
    return {
        "tariffs": tariffs,
        "debts": debts,
        "sources": sources,
        "historicalWaterArrears": water_arrears.lookup(address),
    }


@router.get("/api/v1/map/utilities")
def utility_context(address: str = Query(min_length=3, max_length=500)):
    data = utilities_for_address(address)
    complete = all(source["status"] == "available" for source in data["sources"])
    return JSONResponse(
        data, headers={"Cache-Control": "public, max-age=300" if complete else "no-store"}
    )


@router.get("/api/v1/map/utilities/tariffs")
def tariff_points(bbox: str | None = Query(default=None, max_length=150)):
    bounds = parse_bbox(bbox) if bbox else None
    try:
        data = _tariffs()
    except Exception:  # noqa: BLE001 - any upstream failure becomes an error response
        raise HTTPException(
            503, "SPRK tarifi pašlaik nav pieejami.", headers=_UNAVAILABLE
        ) from None
    features = []
    for row in data["records"]:
        geometry = row["geometry"]
        if not geometry:
            continue
        lng, lat = geometry["coordinates"]
        if bounds and not (bounds[0] <= lng <= bounds[2] and bounds[1] <= lat <= bounds[3]):
            continue
        features.append(
            {
                "type": "Feature",
                "id": row["id"],
                "geometry": geometry,
                "properties": {k: v for k, v in row.items() if k != "geometry"},
            }
        )
    return JSONResponse(
        {
            "type": "FeatureCollection",
            "features": features,
            "source": data["source"],
            "aggregates": False,
            "limited": False,
            "total": len(features),
        },
        headers=_tariff_cache(data),
    )


def _tariff_cache(data):
    return {"Cache-Control": "no-store" if data["source"].get("stale") else "public, max-age=900"}


@router.get("/api/v1/map/utilities/tariff-areas")
def tariff_areas(
    bbox: str | None = Query(default=None, max_length=150),
    zoom: float = Query(default=7, ge=0, le=24),
):
    bounds = parse_bbox(bbox) if bbox else None
    try:
        boundaries, geometries = context_tariff_areas.load_boundaries()
        data = _tariffs()
        result = context_tariff_areas.area_collection(data, boundaries, geometries, bounds, zoom)
    except Exception:  # noqa: BLE001 - any upstream failure becomes an error response
        raise HTTPException(
            503, "Tarifu teritoriju dati pašlaik nav pieejami.", headers=_UNAVAILABLE
        ) from None
    return JSONResponse(result, headers=_tariff_cache(data))
