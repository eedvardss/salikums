"""Isolated procurement-plans and explicit contract-lineage REST endpoints."""

from fastapi import APIRouter, HTTPException, Query

from . import contract_history, opportunities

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
