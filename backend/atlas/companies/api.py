"""Company search and one company's profile, comparisons and register records."""

import csv
import io
import re
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response

from .. import services
from ..addresses.context import get_company_address
from ..core.publication import require_publication
from ..core.query_params import Limit, Offset, SearchText
from ..core.registration_numbers import COMPANY_NUMBER
from ..funding import deminimis, lad_support
from ..jobs import vacancies
from ..models import CompanyOverview, Relationships, SearchResult
from ..registers import environment as registers_environment
from ..registers import ip_rights, licences
from ..sanctions import service as sanctions_service
from ..webpresence import publication as webpresence_publication
from . import register_facts
from .competitors import load as load_competitors
from .industry_ratios import load as load_industry_ratios
from .profile import CompanyNotFound

router = APIRouter()
# Industry comparisons cover companies with a current 11-digit number only.
CURRENT_NUMBER = r"[0-9]{11}"
FINANCIAL_CSV_FIELDS = [
    "year", "period_start", "period_end", "type", "currency", "turnover", "profit", "profit_after_tax",
    "extraordinary_dividends", "assets", "equity", "employees", "cash", "current_assets",
    "current_liabilities", "liabilities", "operating_cash_flow", "investing_cash_flow", "financing_cash_flow",
]  # fmt: skip


def _check_number(registration_number, pattern=COMPANY_NUMBER):
    if not re.fullmatch(pattern, registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")


@router.get("/api/v1/companies", response_model=SearchResult)
def search(q: SearchText = "", limit: Limit = 20, offset: Offset = 0):
    return services.search_companies(q, limit, offset)


@router.get(
    "/api/v1/companies/{registration_number}/relationships",
    response_model=Relationships,
)
def relationships(registration_number: str, depth: Annotated[int, Query(ge=1, le=4)] = 1):
    return services.get_relationships(registration_number, depth)


@router.get("/api/v1/companies/{registration_number}/financials.csv")
def financial_export(registration_number: str):
    financials = services.get_financials(registration_number)
    output = io.StringIO()
    writer = csv.DictWriter(output, FINANCIAL_CSV_FIELDS, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(financials)
    # get_financials matched the number exactly against storage, so it is not an arbitrary header value.
    filename = registration_number
    if not filename.isalnum():
        filename = "company"
    return Response(
        "﻿" + output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}-financials.csv"'},
    )


@router.get("/api/v1/companies/{registration_number}/competitors")
def industry_comparison(
    registration_number: str,
    year: Annotated[int, Query(ge=1900, le=2200)],
    scope: Literal["class", "division"] = "class",
    sort: Literal["turnover", "profit_after_tax", "margin", "employees"] = "turnover",
    direction: Literal["asc", "desc"] = "desc",
    similar: bool = False,
    offset: Offset = 0,
):
    require_publication()
    _check_number(registration_number, CURRENT_NUMBER)
    result = load_competitors(registration_number, year, scope, sort, direction, similar, offset)
    if result is None:
        raise CompanyNotFound(registration_number)
    return result


@router.get("/api/v1/companies/{registration_number}/industry-ratios")
def industry_ratios(
    registration_number: str,
    year: Annotated[int, Query(ge=1900, le=2200)],
    scope: Literal["class", "division"] = "class",
    similar: bool = False,
):
    require_publication()
    _check_number(registration_number, CURRENT_NUMBER)
    result = load_industry_ratios(registration_number, year, scope, similar)
    if result is None:
        raise CompanyNotFound(registration_number)
    return result


@router.get("/api/v1/companies/{registration_number}/address")
def company_address(
    registration_number: str,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
):
    require_publication()
    return get_company_address(registration_number, limit, offset)


@router.get("/api/v1/companies/{registration_number}/licences")
def company_licences(
    registration_number: str,
    source: Annotated[str | None, Query(pattern=r"^[a-z]+:[a-z_]+$", max_length=64)] = None,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    limit: Annotated[int, Query(ge=1, le=licences.MAX_PAGE)] = licences.PAGE,
):
    """Licence/register records held under this exact registration number."""
    _check_number(registration_number)
    return licences.company_licences(registration_number, source, offset, limit)


@router.get("/api/v1/companies/{registration_number}/trademarks")
def company_trademarks(
    registration_number: str,
    kind: Annotated[Literal["trademark", "design"] | None, Query()] = None,
    status: Annotated[Literal["active", "pending", "ended"] | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    """Trademarks and designs of the Latvian Patent Office linked to this exact company."""
    _check_number(registration_number)
    return ip_rights.company_rights(registration_number, kind, status, limit, offset)


@router.get("/api/v1/companies/{registration_number}/rural-support")
def company_rural_support(registration_number: str):
    """LAD rural and fisheries support linked to this exact registration number."""
    _check_number(registration_number)
    return lad_support.company_support(registration_number)


@router.get("/api/v1/companies/{registration_number}/environment")
def company_environment(registration_number: str):
    """VVD permits plus EU ETS / E-PRTR installations linked to this exact registration number."""
    _check_number(registration_number)
    return registers_environment.company_environment(registration_number)


@router.get("/api/v1/companies/{registration_number}/state-aid")
def company_state_aid(registration_number: str):
    """De minimis (state aid) granted to this exact registration number, with source and licence."""
    _check_number(registration_number)
    return deminimis.company_aid(registration_number)


@router.get("/api/v1/companies/{registration_number}/records")
def company_records(registration_number: str):
    """Official register facts (decisions, lists, complaints, statuses) under this number."""
    _check_number(registration_number)
    return register_facts.company_records(registration_number)


@router.get("/api/v1/companies/{registration_number}/vacancies")
def company_vacancies(registration_number: str):
    """Open NVA vacancies of this employer and its open-vacancy count per month."""
    _check_number(registration_number)
    return vacancies.company_vacancies(registration_number)


@router.get("/api/v1/companies/{registration_number}/sanctions")
def company_sanctions(registration_number: str):
    """The company and its UR role holders screened against the imported sanctions lists."""
    _check_number(registration_number)
    return sanctions_service.company_sanctions(registration_number)


@router.get("/api/v1/companies/{registration_number}", response_model=CompanyOverview)
def overview(registration_number: str):
    result = services.get_company(registration_number)
    result["web_presence"] = webpresence_publication.lookup(registration_number)
    return result
