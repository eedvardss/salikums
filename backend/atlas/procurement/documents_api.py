"""Search over the imported EIS contract documents."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query

from ..core.query_params import CompanyFilter, Limit, SearchText
from . import documents as procurement_documents

router = APIRouter()


@router.get("/api/v1/procurement")
def procurement_search(
    q: SearchText = "",
    company: CompanyFilter = "",
    role: Literal["all", "buyer", "supplier"] = "all",
    limit: Limit = 20,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
):
    return procurement_documents.search(q, company, role, limit, offset)
