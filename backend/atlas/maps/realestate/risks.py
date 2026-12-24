"""One compact "risks and surroundings" summary for a clicked parcel or building.

Every check samples an already integrated local store (vector snapshots, cadastral
packets, GEO RĪGA and TAPIS layers) in parallel; nothing reaches an external service.
Each row says which of three things is true: a signal was found, the territory is
covered and nothing was found ("clear"), or the source does not cover it ("nodata").
Thresholds are fixed and listed in ``THRESHOLDS``. The card never rates property value.
"""

from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query

from ..georiga import layers as georiga_layers
from . import cadastral_profile
from .risk_checks import (
    THRESHOLDS,
    check_contamination,
    check_degraded,
    check_flood,
    check_heritage,
    check_nature,
    check_noise,
    check_zone,
    risk_part,
    risk_row,
)
from .risk_sampling import overlaps, subject

router = APIRouter(prefix="/api/v1/map/property-risks", tags=["map"])
_POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="property-risks")
_SLOW_SECONDS = 12


class _Encumbrances:
    """Lazy, shared cadastral profile of the parcel; None when the packet is unavailable."""

    def __init__(self, parcel):
        self.parcel = parcel
        self.date = None
        self.error = None
        self.items = None
        if parcel:
            try:
                data = cadastral_profile.profile("parcel", parcel)
                if "encumbrance" not in data["unavailable"]:
                    self.items = data["encumbrances"]
                    # profile() reads (parcel, valuation, encumbrance) in that order and
                    # appends a source per available packet, so the encumbrance source is
                    # last. Other packets may be newer; their date is not this one's.
                    self.date = data["sources"][-1].get("preparedAt") or None
            except Exception as error:  # noqa: BLE001 - reported as an unavailable source
                self.error = error

    def select(self, predicate):
        return None if self.items is None else predicate(self.items)


_CHECKS = (
    check_heritage,
    check_noise,
    check_flood,
    check_contamination,
    check_degraded,
    check_nature,
    check_zone,
)


def _in_riga(ctx, reference):
    if (ctx["parcel"] or ctx["building"] or "").startswith("0100"):
        return True
    zoning = georiga_layers.current("rigaZoningFloors")[1]
    if reference or zoning is None:
        return False
    with zoning.connect() as db:
        return bool(overlaps(db, ctx["geometry"]))


def _checked_row(check, job):
    try:
        return job.result(timeout=_SLOW_SECONDS)
    except Exception:  # noqa: BLE001 - one failed source must not hide the others
        name = check.__name__.removeprefix("check_")
        part = risk_part(name, "unavailable", None)
        return risk_row(name, name, [part], [], state="unavailable")


def risks(kind, reference, lng, lat):
    ctx = subject(kind, reference, lng, lat)
    ctx["lat"] = lat
    ctx["in_riga"] = _in_riga(ctx, reference)
    future = _POOL.submit(_Encumbrances, ctx["parcel"])
    try:
        encumbrances = future.result(timeout=_SLOW_SECONDS)
    except FutureTimeout:
        encumbrances = None
    ctx["encumbrance"] = encumbrances.select if encumbrances else lambda pick: None
    ctx["encumbrance_date"] = encumbrances.date if encumbrances else None
    jobs = [(check, _POOL.submit(check, ctx)) for check in _CHECKS]
    rows = [_checked_row(check, job) for check, job in jobs]
    states = [row["state"] for row in rows]
    return {
        "subject": {
            "kind": kind if reference else "point",
            "reference": reference,
            "parcel": ctx["parcel"],
        },
        "rows": rows,
        "summary": {
            "signals": states.count("signal"),
            "clear": states.count("clear"),
            "nodata": states.count("nodata") + states.count("unavailable"),
        },
        "thresholds": THRESHOLDS,
        "generatedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


@router.get("")
def get_risks(
    lng: float = Query(ge=20, le=29),
    lat: float = Query(ge=55, le=59),
    kind: str = Query(default="parcel", pattern="^(parcel|building)$"),
    reference: str = Query(default="", pattern=r"^(\d{11}|\d{14})?$"),
):
    if reference and len(reference) != (11 if kind == "parcel" else 14):
        raise HTTPException(400, "Nederīgs kadastra apzīmējums.")
    return risks(kind, reference, lng, lat)
