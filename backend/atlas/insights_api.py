"""Public-source project evidence and descriptive company event comparisons."""

from typing import Literal

from fastapi import APIRouter, Query

from . import company_events, funding, funding_indicators
from .publication import require_publication

router = APIRouter()


@router.get('/api/v1/funding/{reference}/trail')
def project_money_trail(
    reference: str,
    limit: int = Query(default=10, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=10000),
):
    require_publication(person=True)
    return funding.trail(reference, limit, offset)


@router.get('/api/v1/funding/{reference}/indicators')
def project_indicators(
    reference: str,
    limit: int = Query(default=10, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=10000),
):
    require_publication(person=True)
    return funding_indicators.load(reference, limit, offset)


@router.get('/api/v1/companies/{registration_number}/before-after')
def company_before_after(
    registration_number: str,
    event: str = Query(default='', pattern=r'^(?:[a-f0-9]{24})?$'),
    reference_year: int | None = Query(default=None, ge=1900, le=2200),
    report_type: str = Query(default='UGP', max_length=20, pattern=r'^[A-Za-z0-9_]+$'),
    currency: Literal['EUR', 'LVL'] = 'EUR',
):
    require_publication(person=True)
    return company_events.load(
        registration_number,
        event_id=event,
        reference_year=reference_year,
        report_type=report_type,
        currency=currency,
    )
