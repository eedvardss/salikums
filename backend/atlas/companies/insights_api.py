"""Public-source project evidence and descriptive company event comparisons."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from ..core.publication import person_publication_enabled, require_publication
from ..funding import indicators as funding_indicators
from ..funding import projects as funding_projects
from . import chronology, events

router = APIRouter()


@router.get("/api/v1/funding/{reference}/trail")
def project_money_trail(
    reference: str,
    limit: int = Query(default=10, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=10000),
):
    require_publication()
    return funding_projects.trail(reference, limit, offset)


@router.get("/api/v1/funding/{reference}/indicators")
def project_indicators(
    reference: str,
    limit: int = Query(default=10, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=10000),
):
    require_publication()
    return funding_indicators.load(reference, limit, offset)


@router.get("/api/v1/companies/{registration_number}/before-after")
def company_before_after(
    registration_number: str,
    event: str = Query(default="", pattern=r"^(?:[a-f0-9]{24})?$"),
    reference_year: int | None = Query(default=None, ge=1900, le=2200),
    report_type: str = Query(default="UGP", max_length=20, pattern=r"^[A-Za-z0-9_]+$"),
    currency: Literal["EUR", "LVL"] = "EUR",
):
    require_publication()
    return events.load(
        registration_number,
        event_id=event,
        reference_year=reference_year,
        report_type=report_type,
        currency=currency,
    )


@router.get("/api/v1/companies/{registration_number}/chronology")
def company_chronology(
    registration_number: str,
    limit: int = Query(default=50, ge=1, le=chronology.MAX_LIMIT),
    offset: int = Query(default=0, ge=0, le=chronology.MAX_OFFSET),
):
    """Dated register events, newest first. Without person approval, events naming people are omitted."""
    require_publication()
    if not registration_number.isdigit() or len(registration_number) != 11:
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    try:
        return chronology.load_company(
            registration_number, limit, offset, person_publication_enabled()
        )
    except chronology.CompanyMissing:
        raise HTTPException(404, "Uzņēmums nav atrasts.") from None


@router.get("/api/v1/people/{reference}/chronology")
def person_chronology(
    reference: str,
    limit: int = Query(default=50, ge=1, le=chronology.MAX_LIMIT),
    offset: int = Query(default=0, ge=0, le=chronology.MAX_OFFSET),
):
    """The resolved person's own dated UR roles; the same data the person page shows."""
    require_publication(person=True)
    return chronology.load_person(reference, limit, offset)
