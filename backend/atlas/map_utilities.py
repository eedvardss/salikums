"""Official service-area heat tariffs and dated building-level utility debts.

Provider publications are fixed, anonymous URLs. No resident or apartment debt
records are collected. Missing/ambiguous addresses never become zero debt.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from html import unescape
from html.parser import HTMLParser
from io import BytesIO
import json
import logging
import math
import os
from pathlib import Path
import re
import tempfile
import threading
import time
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from pypdf import PdfReader

router = APIRouter()
TARIFF_PAGE = "https://www.sprk.gov.lv/lv/tarifi-9"
TARIFF_DATA = "https://infogram.com/siltumenergijas-apgades-pakalpojumu-tarifu-karte-1hxr4zloongo6yo"
RS_PAGE = "https://www.rs.lv/saturs/daudzdzivoklu-maju-ipasnieku-paradi"
RU_PAGE = "https://www.rigasudens.lv/lv/maksajumu-paradi-daudzdzivoklu-majas"
_MAX_BYTES = 8 * 1024 * 1024
_TTL = 6 * 3600
_STALE_TTL = 24 * 3600
_RETRY_TTL = 10
_CACHE_DIR = Path(__file__).resolve().parents[2] / ".runtime" / "utility-sources"
_LOG = logging.getLogger(__name__)
_CACHE = {}
_LOCKS = {key: threading.Lock() for key in ("tariffs", "rs", "ru")}
_POOL = ThreadPoolExecutor(max_workers=3, thread_name_prefix="utility-source")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_HTTP = build_opener(_NoRedirect())


def _fetch(url):
    host = urlsplit(url).hostname
    if urlsplit(url).scheme != "https" or host not in {"infogram.com", "www.rs.lv", "www.rigasudens.lv"}:
        raise ValueError("Unexpected source URL")
    req = Request(url, headers={"User-Agent": "Salikums/1.0 public-map", "Accept": "text/html,application/pdf"})
    # A single bounded retry handles transient timeouts/5xx. Access denials,
    # redirects and other 4xx responses are never worked around or retried.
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
    return datetime.now(timezone.utc).isoformat()


def _snapshot_age(value):
    try:
        fetched = datetime.fromisoformat(value["source"]["fetchedAt"])
        if fetched.tzinfo is None:
            return None
        age = (datetime.now(timezone.utc) - fetched).total_seconds()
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
        if envelope.get("version") != 1 or source.get("url") != expected_url or _snapshot_age(value) is None:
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
    stage = None
    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=_CACHE_DIR, suffix=".tmp", delete=False) as handle:
            stage = Path(handle.name)
            json.dump({"version": 1, "data": value}, handle, ensure_ascii=False)
        os.replace(stage, _CACHE_DIR / f"{key}.json")
    except OSError as exc:
        _LOG.warning("Could not persist verified utility snapshot %s: %s", key, exc)
    finally:
        if stage and stage.exists():
            stage.unlink(missing_ok=True)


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


def _normalise(value):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", value).casefold()).strip()


def _locality(value):
    return re.sub(r" (?:ciems|pilsēta)$", "", _normalise(value))


def _cell(row, index):
    value = row[index] if len(row) > index else None
    return str(value.get("value", "")).strip() if isinstance(value, dict) else ""


def _safe_link(value):
    if isinstance(value, str) and urlsplit(value).scheme in {"https", "http"} and len(value) <= 1000:
        return value
    return None


def parse_tariffs(html):
    marker = "window.infographicData="
    payload = json.JSONDecoder().raw_decode(html.split(marker, 1)[1])[0]
    updated = payload.get("updatedAt")
    if not isinstance(updated, str) or not re.match(r"^20\d\d-\d\d-\d\dT", updated):
        raise ValueError("Tariff publication has no date")
    entities = payload["elements"]["content"]["content"]["entities"]
    records = []
    for entity in entities.values():
        sheets = entity.get("props", {}).get("chartData", {}).get("data", [])
        for rows in sheets:
            for row in rows:
                if not isinstance(row, list) or len(row) < 7:
                    continue
                try:
                    amount = float(_cell(row, 1).replace(",", "."))
                except ValueError:
                    continue
                provider, scope = _cell(row, 0), _cell(row, 6)
                if not scope.startswith("Darbības teritorija:") or not provider or not 0 < amount < 2000:
                    continue
                territory = scope.split(":", 1)[1].strip()
                if len(territory) > 500:
                    continue
                # These coordinates represent a service area, not connected buildings.
                coords = re.fullmatch(r"\s*([0-9]+\.[0-9]+)[, ]+([0-9]+\.[0-9]+),?\s*", _cell(row, 3))
                geometry = None
                if coords:
                    lat, lng = map(float, coords.groups())
                    if 55.5 <= lat <= 58.2 and 20.8 <= lng <= 28.4:
                        geometry = {"type": "Point", "coordinates": [lng, lat]}
                record = {
                    "id": f"heat-{len(records)}", "provider": provider,
                    "territory": territory, "tariff": amount, "unit": "EUR/MWh",
                    "vat": "excluded" if "bez PVN" in _cell(row, 5) else "unspecified",
                    "title": territory + " · " + f"{amount:.2f}".replace(".", ",") + " €/MWh",
                    "sourceUpdatedAt": updated, "sourceUrl": TARIFF_PAGE,
                    "decisionUrl": _safe_link(row[1].get("href")) if isinstance(row[1], dict) else None,
                    "scope": "service-area", "geometry": geometry,
                }
                records.append(record)
    if not records or len(records) > 2000:
        raise ValueError("No valid tariff records")
    return {"records": records, "source": {"name": "SPRK", "url": TARIFF_PAGE,
            "updatedAt": updated, "fetchedAt": _now(),
            "note": "Pakalpojuma teritorijas tarifs; punkts neapliecina konkrētas ēkas pieslēgumu centralizētajai apkurei."}}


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
        if (path.scheme != "https" or path.hostname != urlsplit(page).hostname
                or not path.path.startswith("/sites/default/files/") or not path.path.lower().endswith(".pdf")):
            continue
        # RS has one monthly report; RU explicitly labels debt and agreement PDFs.
        if provider == "rs" and "paradi" not in path.path.casefold():
            continue
        if provider == "ru" and not any(word in _normalise(label) for word in ("parād", "vienošan")):
            continue
        if url not in [item[0] for item in links]:
            links.append((url, "repayment-agreement" if "vienošan" in _normalise(label) else "reported-debt"))
    if not links:
        raise ValueError("No current debt publication linked")
    return links[:3]


def _building_key(value, require_riga=False):
    parts = [part.strip() for part in value.split(",") if part.strip()]
    if require_riga and not any(_normalise(part) == "rīga" for part in parts):
        return None
    if require_riga:
        parts = [part for part in parts if _normalise(part) != "rīga" and not re.fullmatch(r"LV-\d{4}", part, re.I)]
        if len(parts) != 1:
            return None
        value = parts[0]
        # Only an explicitly separated apartment suffix is removed. Building k-1 stays.
        value = re.sub(r"\s+-\s*\d+[A-Za-z]?\s*$", "", value)
    elif len(parts) != 1:
        return None  # combined addresses are not attributable to one building
    value = _normalise(value)
    value = re.sub(r"\s*([/-])\s*", r"\1", value)
    if not re.search(r"(?:iela|gatve|bulvāris|līnija|šķērslīnija|gāte|aleja|laukums|dambis) \d+[a-zā-ž]?(?:/\d+[a-zā-ž]?)?(?: k-\d+)?$", value):
        return None
    return value


def parse_debts(text, source_url, provider, kind="reported-debt"):
    header = text[:1200]
    match = re.search(r"(?:uz\s*)?(\d{2})[._](\d{2})[._](20\d{2})", header)
    if not match:
        raise ValueError("Debt report has no source date")
    as_of = date(int(match[3]), int(match[2]), int(match[1]))
    if as_of > date.today():
        raise ValueError("Future debt snapshot")
    records = {}
    for line in text.splitlines():
        # Require whitespace between the address and an amount with exactly cents.
        pattern = r"\s*(.+?)\s{2,}([0-9][0-9 \u00a0]*[.,][0-9]{2})"
        if provider == "ru" and kind == "repayment-agreement":
            pattern += r"(?:\s{2,}(kavē))?"
        row = re.fullmatch(pattern + r"\s*", line)
        if not row:
            continue
        address = row[1].strip()
        key = _building_key(address, require_riga=provider == "ru")
        if not key:
            continue
        amount = float(re.sub(r"[ \u00a0]", "", row[2]).replace(",", "."))
        if amount <= 0 or not math.isfinite(amount):
            continue
        record = {"provider": "Rīgas Siltums" if provider == "rs" else "Rīgas ūdens",
                  "kind": kind, "amount": amount, "currency": "EUR", "asOf": as_of.isoformat(),
                  "address": address, "sourceUrl": source_url,
                  "scope": "building-repayment-balance" if kind == "repayment-agreement" else "building-total"}
        if kind == "repayment-agreement":
            record["repaymentDelayed"] = bool(row.lastindex == 3 and row[3])
        if key in records:
            records[key] = None  # Ambiguous duplicate; never sum or pick one.
        else:
            records[key] = record
    if not records:
        raise ValueError("Debt report contained no safely parsed building records")
    return {"records": records, "asOf": as_of.isoformat()}


def _debts(provider):
    page = RS_PAGE if provider == "rs" else RU_PAGE
    def load():
        docs = _pdf_links(_fetch(page).decode("utf-8"), page, provider)
        snapshots = []
        for url, kind in docs:
            raw = _fetch(url)
            if not raw.startswith(b"%PDF"):
                raise ValueError("Expected PDF")
            reader = PdfReader(BytesIO(raw), strict=False)
            if len(reader.pages) > 150:
                raise ValueError("Report has too many pages")
            text = "\n".join(p.extract_text(extraction_mode="layout") for p in reader.pages)
            snapshots.append(parse_debts(text, url, provider, kind))
        return {"snapshots": snapshots, "source": {"name": "Rīgas Siltums" if provider == "rs" else "Rīgas ūdens",
                "url": page, "fetchedAt": _now(), "asOf": max(s["asOf"] for s in snapshots)}}
    return _cached(provider, load)


def utilities_for_address(address):
    locality_tokens = {_locality(part) for part in address.split(",")}
    key = _building_key(address, require_riga=True)
    jobs = {"tariffs": _POOL.submit(_tariffs)}
    if key:
        jobs.update({provider: _POOL.submit(_debts, provider) for provider in ("rs", "ru")})
    tariffs, debts, sources = [], [], []
    for name, future in jobs.items():
        try:
            result = future.result(timeout=28)
        except Exception as exc:
            _LOG.warning("Utility context source %s could not complete (%s): %s", name, type(exc).__name__, exc)
            sources.append({"name": {"tariffs": "SPRK", "rs": "Rīgas Siltums", "ru": "Rīgas ūdens"}[name], "status": "unavailable"})
            continue
        sources.append({**result["source"], "status": "stale" if result["source"].get("stale") else "available"})
        if name == "tariffs":
            tariffs = [{**{k: v for k, v in row.items() if k != "geometry"}, "stale": bool(result["source"].get("stale"))} for row in result["records"]
                       if _locality(row["territory"]) in locality_tokens]
        else:
            for snapshot in result["snapshots"]:
                if row := snapshot["records"].get(key):
                    debts.append({**row, "stale": bool(result["source"].get("stale"))})
    return {"tariffs": tariffs, "debts": debts, "sources": sources}


@router.get("/api/v1/map/utilities")
def utility_context(address: str = Query(min_length=3, max_length=500)):
    data = utilities_for_address(address)
    complete = all(source["status"] == "available" for source in data["sources"])
    return JSONResponse(data, headers={"Cache-Control": "public, max-age=300" if complete else "no-store"})


@router.get("/api/v1/map/utilities/tariffs")
def tariff_points(bbox: str | None = Query(default=None, max_length=150)):
    bounds = None
    if bbox:
        try:
            bounds = tuple(map(float, bbox.split(",")))
            if (len(bounds) != 4 or not all(math.isfinite(x) for x in bounds)
                    or not (-180 <= bounds[0] < bounds[2] <= 180 and -90 <= bounds[1] < bounds[3] <= 90)):
                raise ValueError
        except (TypeError, ValueError):
            raise HTTPException(400, "Nederīgs kartes apgabals.") from None
    try:
        data = _tariffs()
    except Exception:
        raise HTTPException(503, "SPRK tarifi pašlaik nav pieejami.", headers={"Cache-Control": "no-store", "Retry-After": "10"}) from None
    features = []
    for row in data["records"]:
        geometry = row["geometry"]
        if not geometry:
            continue
        lng, lat = geometry["coordinates"]
        if bounds and not (bounds[0] <= lng <= bounds[2] and bounds[1] <= lat <= bounds[3]):
            continue
        features.append({"type": "Feature", "id": row["id"], "geometry": geometry,
                         "properties": {k: v for k, v in row.items() if k != "geometry"}})
    return JSONResponse({"type": "FeatureCollection", "features": features, "source": data["source"],
                         "aggregates": False, "limited": False, "total": len(features)},
                        headers={"Cache-Control": "no-store" if data["source"].get("stale") else "public, max-age=900"})


@router.get('/api/v1/map/utilities/tariff-areas')
def tariff_areas(bbox: str | None = Query(default=None, max_length=150), zoom: float = Query(default=7, ge=0, le=24)):
    from .map_tariff_areas import load_boundaries, area_collection
    bounds = None
    if bbox:
        try:
            bounds = tuple(map(float, bbox.split(',')))
            if (len(bounds) != 4 or not all(math.isfinite(x) for x in bounds)
                    or not (-180 <= bounds[0] < bounds[2] <= 180 and -90 <= bounds[1] < bounds[3] <= 90)):
                raise ValueError
        except (TypeError, ValueError):
            raise HTTPException(400, 'Nederīgs kartes apgabals.') from None
    try:
        boundaries, geometries = load_boundaries()
        data = _tariffs()
        result = area_collection(data, boundaries, geometries, bounds, zoom)
    except Exception:
        raise HTTPException(503, 'Tarifu teritoriju dati pašlaik nav pieejami.',
                            headers={'Cache-Control':'no-store','Retry-After':'10'}) from None
    return JSONResponse(result, headers={'Cache-Control':'no-store' if data['source'].get('stale') else 'public, max-age=900'})
