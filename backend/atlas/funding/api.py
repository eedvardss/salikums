"""EU-funded projects: search, overview and one project."""

from typing import Literal

from fastapi import APIRouter

from ..core.publication import require_publication
from ..core.query_params import CompanyFilter, Limit, Offset, SearchText
from . import overview as funding_overview
from . import published_projects

router = APIRouter()


@router.get("/api/v1/funding")
def funding_search(
    q: SearchText = "",
    program: Literal["", "1420", "2127", "af"] = "",
    company: CompanyFilter = "",
    role: Literal["", "recipient", "partner", "contractor"] = "",
    limit: Limit = 20,
    offset: Offset = 0,
):
    require_publication()
    return published_projects.search(q, program, company, role, limit, offset)


@router.get("/api/v1/funding/overview")
def funding_overview_route():
    return funding_overview.overview()


@router.get("/api/v1/funding/{reference}")
def funding_detail(reference: str, limit: Limit = 20, offset: Offset = 0):
    require_publication()
    return published_projects.detail(reference, limit=limit, offset=offset)
