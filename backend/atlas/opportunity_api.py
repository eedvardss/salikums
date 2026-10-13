"""Isolated procurement plans, tenders, bidding, awards, catalogue orders and construction REST endpoints."""

import re

from fastapi import APIRouter, HTTPException, Query

from . import (
    award_activity,
    buyer_profile,
    catalogue_activity,
    construction_activity,
    contract_history,
    opportunities,
    procurement_activity,
    procurement_market,
    tender_matches,
)

router = APIRouter()


@router.get("/api/v1/opportunities")
def opportunity_search(
    q: str = Query("", max_length=200),
    period: str = "upcoming",
    company: str = "",
    project: str = "",
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0, le=10_000),
):
    try:
        return opportunities.search(q, period, company, project, limit, offset)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/api/v1/procurement/contracts/{reference}")
def procurement_contract_history(reference: str):
    try:
        return contract_history.history(reference)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/api/v1/procurement/market")
def procurement_market_overview(cpv: str = Query("45", max_length=5)):
    try:
        return procurement_market.overview(cpv)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/api/v1/procurement/market/options")
def procurement_market_options():
    return procurement_market.options()


@router.get("/api/v1/procurement/tenders")
def procurement_tenders(
    q: str = Query("", max_length=200),
    cpv: str = Query("", max_length=8),
    buyer: str = Query("", max_length=11),
    due: str = Query("", max_length=5),
    day: str = Query("", max_length=10),
    value: str = Query("", max_length=9),
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0, le=10_000),
):
    try:
        return procurement_activity.tenders(q, cpv, buyer, limit, offset, due=due, day=day, value=value)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/api/v1/companies/{registration_number}/procurement-activity")
def company_procurement_activity(registration_number: str):
    if not re.fullmatch(r"[0-9]{11}", registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return procurement_activity.company_activity(registration_number)


@router.get("/api/v1/companies/{registration_number}/tender-matches")
def company_tender_matches(registration_number: str, limit: int = Query(20, ge=1, le=50)):
    if not re.fullmatch(r"[0-9]{11}", registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return tender_matches.matches(registration_number, limit)


@router.get("/api/v1/companies/{registration_number}/buyer-profile")
def company_buyer_profile(registration_number: str):
    if not re.fullmatch(r"[0-9]{11}", registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return buyer_profile.profile(registration_number)


def _registration(value):
    if not re.fullmatch(r"[0-9]{11}", value):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return value


@router.get("/api/v1/companies/{registration_number}/procurement-awards")
def company_procurement_awards(
    registration_number: str,
    role: str = Query("all", pattern="^(all|supplier|buyer)$"),
    limit: int = Query(10, ge=1, le=50),
    offset: int = Query(0, ge=0, le=10_000),
):
    return award_activity.company_awards(
        _registration(registration_number), role, limit, offset
    )


@router.get("/api/v1/companies/{registration_number}/catalogue-orders")
def company_catalogue_orders(registration_number: str):
    return catalogue_activity.company_catalogue(_registration(registration_number))


@router.get("/api/v1/companies/{registration_number}/construction")
def company_construction(registration_number: str):
    return construction_activity.company_construction(
        _registration(registration_number)
    )
