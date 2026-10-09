"""Isolated procurement plans, open tenders, bidding and contract-lineage REST endpoints."""

import re

from fastapi import APIRouter, HTTPException, Query

from . import contract_history, opportunities, procurement_activity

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


@router.get("/api/v1/procurement/tenders")
def procurement_tenders(
    q: str = Query("", max_length=200),
    cpv: str = Query("", max_length=8),
    buyer: str = Query("", max_length=11),
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0, le=10_000),
):
    try:
        return procurement_activity.tenders(q, cpv, buyer, limit, offset)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/api/v1/companies/{registration_number}/procurement-activity")
def company_procurement_activity(registration_number: str):
    if not re.fullmatch(r"[0-9]{11}", registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return procurement_activity.company_activity(registration_number)
