"""Historical Rīgas ūdens building arrears: the published snapshot, its map layer and place lookup.

The snapshot is an owner-supplied import of one complete official report
(``python -m atlas.maps.context.import_water_arrears``), dated by the report
itself. It is not a live balance and never scheduled. Buildings absent from the
report are unknown, not €0; ambiguous or unmatched report rows are never shown.
Synthetic fixture snapshots live in their own folder and are served only when
``ATLAS_ALLOW_FIXTURE_LAYERS=true`` outside public mode, always marked as such.
"""

import json
import logging
from collections import namedtuple
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from ...core.paths import RUNTIME
from ...core.publication import fixture_layers_allowed, source_approved
from ..tiles import parse_bbox
from .building_identity import building_key, is_riga, normalise

router = APIRouter()
SNAPSHOT_DIR = RUNTIME / "utility-sources/water-arrears"
FIXTURE_DIR = RUNTIME / "utility-sources/water-arrears-fixture"
ACTIVE = "active.json"
PREVIOUS = "previous.json"
SCHEMA_VERSION = 1
PROVIDER = "Rīgas ūdens"
DEBT = "reported-debt"
REPAYMENT = "repayment-agreement"
KINDS = (DEBT, REPAYMENT)
MAX_BYTES = 32 * 1024 * 1024
_LOG = logging.getLogger(__name__)
Loaded = namedtuple("Loaded", "snapshot reports")


def snapshot_dir(fixture=False):
    return FIXTURE_DIR if fixture else SNAPSHOT_DIR


class _ReportIndex:
    """One report's matched buildings by exact address and by unique building key."""

    def __init__(self, report):
        self.report = report
        self.by_std = {normalise(feature["std"]): feature for feature in report["features"]}
        self.by_key = {
            feature["key"]: feature for feature in report["features"] if feature["key_unique"]
        }
        # Keys the report mentions but cannot attribute to one register address.
        self.unresolved = {}
        for feature in report["features"]:
            if not feature["key_unique"]:
                self.unresolved[feature["key"]] = "ambiguous"
        for field, reason in (
            ("ambiguous", "ambiguous"),
            ("excluded_duplicates", "ambiguous"),
            ("unmatched", "unmatched"),
        ):
            for address in report[field]:
                if key := building_key(address, require_riga=True):
                    self.unresolved.setdefault(key, reason)

    def find(self, address, key):
        return self.by_std.get(normalise(address)) or self.by_key.get(key)


def _validated(snapshot):
    if snapshot.get("schema_version") != SCHEMA_VERSION or snapshot.get("provider") != PROVIDER:
        raise ValueError("Unknown water-arrears snapshot format")
    if not isinstance(snapshot.get("fixture"), bool):
        raise ValueError("Snapshot does not say whether it is test data")
    reports = {}
    for report in snapshot["reports"]:
        if report["kind"] not in KINDS or report["kind"] in reports:
            raise ValueError("Unexpected report kind")
        date.fromisoformat(report["as_of"])
        reports[report["kind"]] = _ReportIndex(report)
    if DEBT not in reports:
        raise ValueError("Snapshot has no reported-debt report")
    return Loaded(snapshot, reports)


@lru_cache(maxsize=4)
def _read(path, mtime_ns):
    return _validated(json.loads(Path(path).read_text()))


def _load(directory, fixture):
    path = directory / ACTIVE
    try:
        stat = path.stat()
        if stat.st_size > MAX_BYTES:
            raise ValueError("Snapshot too large")
        loaded = _read(str(path), stat.st_mtime_ns)
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        _LOG.warning("Water-arrears snapshot %s unusable (%s): %s", path, type(exc).__name__, exc)
        return None
    # A real folder never serves test data, and the fixture folder never passes as real.
    return loaded if loaded.snapshot["fixture"] is fixture else None


def active():
    """The snapshot to serve, or None: a fixture only when explicitly allowed, else the real import."""
    if fixture_layers_allowed() and (fixture := _load(FIXTURE_DIR, True)):
        return fixture
    if source_approved("ATLAS_UTILITY_DEBTS_APPROVED"):
        return _load(SNAPSHOT_DIR, False)
    return None


def _missing():
    reason = "not-loaded" if source_approved("ATLAS_UTILITY_DEBTS_APPROVED") else "not-approved"
    return {"available": False, "reason": reason, "provider": PROVIDER}


def metadata(kind=DEBT):
    """Provenance and counts of the active report; ``available: false`` with a reason when none."""
    return _metadata(active(), kind)


def _metadata(loaded, kind):
    if loaded is None:
        return _missing()
    index = loaded.reports.get(kind)
    if index is None:
        return {**_missing(), "reason": "kind-not-loaded", "fixture": loaded.snapshot["fixture"]}
    report = index.report
    return {
        "available": True,
        "provider": PROVIDER,
        "kind": kind,
        "kinds": list(loaded.reports),
        "asOf": report["as_of"],
        "sourceUrl": report["source_url"],
        "fixture": loaded.snapshot["fixture"],
        "importedAt": loaded.snapshot["imported_at"],
        "pages": report["pages"],
        "sha256": report["sha256"],
        "dateCheck": report["date_check"],
        "scope": "building-repayment-balance" if kind == REPAYMENT else "building-total",
        "statistics": report["statistics"],
    }


def _record(report, feature):
    record = {
        "provider": PROVIDER,
        "kind": report["kind"],
        "amount": feature["amount"],
        "currency": feature["currency"],
        "scope": feature["scope"],
        "asOf": report["as_of"],
        "sourceUrl": report["source_url"],
        "address": feature["std"],
        "reportAddress": feature["address"],
    }
    if report["kind"] == REPAYMENT:
        record["repaymentDelayed"] = feature["repaymentDelayed"]
    return record


def _unresolved_reason(loaded, key):
    return next(
        (index.unresolved[key] for index in loaded.reports.values() if key in index.unresolved),
        None,
    )


def lookup(address):
    """The historical report's answer for one clicked address, or None when no report is loaded.

    ``listed``: in the reported-debt report. ``not-listed``: a Rīga building the
    report does not mention, which is unknown and not €0. ``not-attributable``:
    outside Rīga, not one building, or a report row that cannot be tied to one address.
    """
    loaded = active()
    if loaded is None:
        return None
    debt = loaded.reports[DEBT].report
    result = {
        "provider": PROVIDER,
        "asOf": debt["as_of"],
        "sourceUrl": debt["source_url"],
        "fixture": loaded.snapshot["fixture"],
    }
    key = building_key(address, require_riga=True)
    if key is None:
        reason = "unrecognised-address" if is_riga(address) else "outside-riga"
        return {**result, "status": "not-attributable", "reason": reason, "records": []}
    found = {kind: index.find(address, key) for kind, index in loaded.reports.items()}
    records = [
        _record(loaded.reports[kind].report, feature) for kind, feature in found.items() if feature
    ]
    if found[DEBT]:
        return {**result, "status": "listed", "records": records}
    if reason := _unresolved_reason(loaded, key):
        return {**result, "status": "not-attributable", "reason": reason, "records": []}
    return {**result, "status": "not-listed", "records": records}


def _feature(report, feature, fixture):
    properties = {
        "id": f"water-arrears-{report['kind']}-{feature['code']}",
        "code": feature["code"],
        "reportKind": report["kind"],
        "address": feature["std"],
        "reportAddress": feature["address"],
        "amount": feature["amount"],
        "currency": feature["currency"],
        "scope": feature["scope"],
        "match": feature["match"],
        "asOf": report["as_of"],
        "sourceUrl": report["source_url"],
        "provider": PROVIDER,
        "fixture": fixture,
    }
    if report["kind"] == REPAYMENT:
        properties["repaymentDelayed"] = feature["repaymentDelayed"]
    return {
        "type": "Feature",
        "id": properties["id"],
        "geometry": {"type": "Point", "coordinates": [feature["lng"], feature["lat"]]},
        "properties": properties,
    }


def _inside(feature, bounds):
    return not bounds or (
        bounds[0] <= feature["lng"] <= bounds[2] and bounds[1] <= feature["lat"] <= bounds[3]
    )


def _headers(meta):
    shareable = meta["available"] and not meta["fixture"]
    return {"Cache-Control": "public, max-age=300" if shareable else "no-store"}


@router.get("/api/v1/map/utilities/water-arrears")
def water_arrears_metadata(kind: Literal["reported-debt", "repayment-agreement"] = DEBT):
    meta = metadata(kind)
    return JSONResponse(meta, headers=_headers(meta))


@router.get("/api/v1/map/utilities/water-arrears.geojson")
def water_arrears_layer(
    bbox: str | None = Query(default=None, max_length=150),
    kind: Literal["reported-debt", "repayment-agreement"] = DEBT,
):
    bounds = parse_bbox(bbox) if bbox else None
    loaded = active()
    meta = _metadata(loaded, kind)
    features = []
    if meta["available"]:
        report = loaded.reports[kind].report
        features = [
            _feature(report, feature, loaded.snapshot["fixture"])
            for feature in report["features"]
            if _inside(feature, bounds)
        ]
    collection = {
        "type": "FeatureCollection",
        "features": features,
        "metadata": meta,
        "aggregates": False,
        "limited": False,
        "total": len(features),
    }
    return JSONResponse(collection, headers=_headers(meta))
