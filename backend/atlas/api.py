import csv
import io
import logging
import re
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.exc import SQLAlchemyError
from starlette.background import BackgroundTask

from . import (
    company_web_publication,
    deminimis,
    discovery,
    discovery_export,
    environment,
    funding,
    funding_overview,
    insights_api,
    ip_rights,
    lad_support,
    licences,
    log_privacy,
    map_api,
    map_basemap,
    map_cadastral_details,
    map_cadastral_profile,
    map_cadastre,
    map_community,
    map_construction_cases,
    map_context_tiles,
    map_departures,
    map_environment,
    map_forest_stands,
    map_gateway,
    map_georiga,
    map_georiga_3d,
    map_internet,
    map_market,
    map_meteo,
    map_mobility,
    map_nature,
    map_parcel_lockers,
    map_photo,
    map_planning,
    map_prices,
    map_property_context,
    map_property_deals,
    map_property_layers,
    map_property_risks,
    map_property_tiles,
    map_reality,
    map_relief,
    map_utilities,
    map_vector_cadastre,
    map_vector_context,
    map_vector_environment,
    map_vector_nature,
    map_vector_planning,
    map_vector_summaries,
    map_walk,
    opportunity_api,
    procurement,
    rankings,
    register_facts,
    sanctions,
    screening,
    services,
    universal_search,
    vacancies,
)
from .address_context import get_company_address
from .competitors import load as load_competitors
from .db import engine
from .industry_ratios import load as load_industry_ratios
from .models import (
    CompanyOverview,
    PeopleSearchResult,
    PersonDirectoryResult,
    PersonOverview,
    Relationships,
    SearchResult,
)
from .people import PersonNotFound
from .professional_models import (
    ProfessionalMatches,
    ProfessionalOverview,
    ProfessionalSearchResult,
)
from .professional_service import ProfessionalNotFound
from .publication import PublicationUnavailable, require_publication

# Search text travels in query strings; keep it out of the access log.
log_privacy.install()

app = FastAPI(
    title="Company Atlas API",
    version="0.1.0",
    description="Public-source Latvian company research. Source-aware figures; missing values remain null.",
)

# Registration order is route-matching order; the explicit company routes below
# sit between these routers and the vector-tile routers, as they always have.
for module in (
    universal_search,
    insights_api,
    opportunity_api,
    map_api,
    map_photo,
    map_basemap,
    map_relief,
    map_reality,
    map_nature,
    map_environment,
    map_property_layers,
    map_property_tiles,
    map_cadastre,
    map_property_context,
    map_property_deals,
    map_property_risks,
    map_forest_stands,
    map_utilities,
    map_cadastral_profile,
    map_cadastral_details,
    map_market,
    map_prices,
    map_meteo,
    map_mobility,
    map_parcel_lockers,
    map_community,
    map_construction_cases,
    map_departures,
    map_walk,
    map_internet,
    map_planning,
    map_gateway,
    map_georiga,
    map_georiga_3d,
    company_web_publication,
):
    app.include_router(module.router)

SearchText = Annotated[str, Query(max_length=200)]
Limit = Annotated[int, Query(ge=1, le=50)]
Offset = Annotated[int, Query(ge=0, le=10000)]
CompanyFilter = Annotated[str, Query(pattern=r"^(?:[0-9]{11})?$")]
Amount = Annotated[float | None, Query(ge=0, le=1e15, allow_inf_nan=False)]
Headcount = Annotated[float | None, Query(ge=0, le=1e8, allow_inf_nan=False)]
FINANCIAL_CSV_FIELDS = [
    "year", "period_start", "period_end", "type", "currency", "turnover", "profit", "profit_after_tax",
    "extraordinary_dividends", "assets", "equity", "employees", "cash", "current_assets",
    "current_liabilities", "liabilities", "operating_cash_flow", "investing_cash_flow", "financing_cash_flow",
]  # fmt: skip


def _error(status, detail, headers=None):
    return JSONResponse(status_code=status, content={"detail": detail}, headers=headers)


@app.exception_handler(PublicationUnavailable)
async def publication_not_enabled(request, exc):
    return _error(
        503,
        "Datu publicēšana šajā pakalpojumā vēl nav iespējota.",
        {"Cache-Control": "no-store"},
    )


@app.exception_handler(ProfessionalNotFound)
async def missing_professional(request, exc):
    return _error(404, "Profesionālais ieraksts nav atrasts.")


@app.exception_handler(PersonNotFound)
async def missing_person(request, exc):
    return _error(404, "Personas ieraksts nav atrasts.")


@app.exception_handler(services.CompanyNotFound)
async def missing_company(request, exc):
    return _error(404, "Uzņēmums nav atrasts.")


@app.exception_handler(SQLAlchemyError)
async def database_unavailable(request, exc):
    logging.getLogger(__name__).exception("Database request failed", exc_info=exc)
    return _error(503, "Dati īslaicīgi nav pieejami. Lūdzu, mēģiniet vēlreiz.")


@app.get("/api/v1/professionals", response_model=ProfessionalSearchResult)
def professionals(q: SearchText = "", limit: Limit = 20, offset: Offset = 0):
    return services.search_professionals(q, limit, offset)


@app.get("/api/v1/professionals/{reference}", response_model=ProfessionalOverview)
def professional(
    reference: str,
    limit: Limit = 50,
    affiliation_offset: Offset = 0,
    credential_offset: Offset = 0,
    history_offset: Offset = 0,
):
    return services.get_professional(
        reference, limit, affiliation_offset, credential_offset, history_offset
    )


@app.get(
    "/api/v1/people/{reference}/professional-matches",
    response_model=ProfessionalMatches,
)
def person_professionals(reference: str, limit: Limit = 20, offset: Offset = 0):
    return services.get_professional_matches(reference, limit, offset)


@app.get("/api/v1/health")
def health():
    return services.health()


@app.get("/health", include_in_schema=False)
def health_alias():
    return services.health()


@app.get("/api/v1/sources")
def source_status():
    require_publication()
    with engine().connect() as conn:
        data = services.snapshot(conn)
        official = register_facts.catalogue(conn) + vacancies.catalogue(conn)
    return {
        "snapshot_at": data["observed_at"].isoformat(),
        "sources": data["sources"] + official,
        "counts": data["counts"],
    }


@app.get("/api/v1/companies", response_model=SearchResult)
def search(q: SearchText = "", limit: Limit = 20, offset: Offset = 0):
    return services.search_companies(q, limit, offset)


@app.get(
    "/api/v1/companies/{registration_number}/relationships",
    response_model=Relationships,
)
def relationships(
    registration_number: str, depth: Annotated[int, Query(ge=1, le=4)] = 1
):
    return services.get_relationships(registration_number, depth)


@app.get("/api/v1/companies/{registration_number}/financials.csv")
def financial_export(registration_number: str):
    detail = services.get_company(registration_number)
    output = io.StringIO()
    writer = csv.DictWriter(output, FINANCIAL_CSV_FIELDS, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(detail["financials"])
    # Known company registration number from storage, not an arbitrary header value.
    filename = detail["company"]["registration_number"]
    if not filename.isalnum():
        filename = "company"
    return Response(
        "﻿" + output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}-financials.csv"'
        },
    )


@app.get("/api/v1/companies/{registration_number}/competitors")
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
    if not re.fullmatch(r"\d{11}", registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    result = load_competitors(
        registration_number, year, scope, sort, direction, similar, offset
    )
    if result is None:
        raise services.CompanyNotFound(registration_number)
    return result


@app.get("/api/v1/companies/{registration_number}/industry-ratios")
def industry_ratios(
    registration_number: str,
    year: Annotated[int, Query(ge=1900, le=2200)],
    scope: Literal["class", "division"] = "class",
    similar: bool = False,
):
    require_publication()
    if not re.fullmatch(r"\d{11}", registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    result = load_industry_ratios(registration_number, year, scope, similar)
    if result is None:
        raise services.CompanyNotFound(registration_number)
    return result


@app.get("/api/v1/companies/{registration_number}/address")
def company_address(
    registration_number: str,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
):
    require_publication()
    return get_company_address(registration_number, limit, offset)


@app.get("/api/v1/companies/{registration_number}/licences")
def company_licences(
    registration_number: str,
    source: Annotated[
        str | None, Query(pattern=r"^[a-z]+:[a-z_]+$", max_length=64)
    ] = None,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    limit: Annotated[int, Query(ge=1, le=licences.MAX_PAGE)] = licences.PAGE,
):
    """Licence/register records held under this exact registration number."""
    if not re.fullmatch(r"\d{11}", registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return licences.company_licences(registration_number, source, offset, limit)


@app.get("/api/v1/companies/{registration_number}/trademarks")
def company_trademarks(
    registration_number: str,
    kind: Annotated[Literal["trademark", "design"] | None, Query()] = None,
    status: Annotated[Literal["active", "pending", "ended"] | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    """Trademarks and designs of the Latvian Patent Office linked to this exact company."""
    if not re.fullmatch(r"\d{9}|\d{11}", registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return ip_rights.company_rights(registration_number, kind, status, limit, offset)


@app.get("/api/v1/companies/{registration_number}/rural-support")
def company_rural_support(registration_number: str):
    """LAD rural and fisheries support linked to this exact registration number."""
    if not re.fullmatch(r"\d{11}", registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return lad_support.company_support(registration_number)


@app.get("/api/v1/companies/{registration_number}/environment")
def company_environment(registration_number: str):
    """VVD permits plus EU ETS / E-PRTR installations linked to this exact registration number."""
    if not re.fullmatch(r"\d{11}", registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return environment.company_environment(registration_number)


@app.get("/api/v1/companies/{registration_number}/state-aid")
def company_state_aid(registration_number: str):
    """De minimis (state aid) granted to this exact registration number, with source and licence."""
    if not re.fullmatch(r"\d{11}", registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return deminimis.company_aid(registration_number)


@app.get("/api/v1/companies/{registration_number}/records")
def company_records(registration_number: str):
    """Official register facts (decisions, lists, complaints, statuses) under this number."""
    if not re.fullmatch(r"\d{11}", registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return register_facts.company_records(registration_number)


@app.get("/api/v1/companies/{registration_number}/vacancies")
def company_vacancies(registration_number: str):
    """Open NVA vacancies of this employer and its open-vacancy count per month."""
    if not re.fullmatch(r"\d{11}", registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return vacancies.company_vacancies(registration_number)


@app.get("/api/v1/companies/{registration_number}/sanctions")
def company_sanctions(registration_number: str):
    """The company and its UR role holders screened against the imported sanctions lists."""
    if not re.fullmatch(r"\d{9}|\d{11}", registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return sanctions.company_sanctions(registration_number)


@app.get("/api/v1/companies/{registration_number}", response_model=CompanyOverview)
def overview(registration_number: str):
    result = services.get_company(registration_number)
    result["web_presence"] = company_web_publication.lookup(registration_number)
    return result


@app.get("/api/v1/people", response_model=PeopleSearchResult)
def people_search(q: SearchText = "", limit: Limit = 20, offset: Offset = 0):
    return services.search_people(q, limit, offset)


@app.get("/api/v1/person-directory", response_model=PersonDirectoryResult)
def person_directory(q: SearchText = "", limit: Limit = 20, offset: Offset = 0):
    return services.search_person_directory(q, limit, offset)


@app.get("/api/v1/people/{reference}", response_model=PersonOverview)
def person_overview(
    reference: str, limit: Limit = 20, offset: Offset = 0, candidate_offset: Offset = 0
):
    return services.get_person(reference, limit, offset, candidate_offset)


@app.get("/api/v1/people/{reference}/sanctions")
def person_sanctions(reference: str):
    """Only UR-recorded sanctions links of this person's register roles; never name-only matches."""
    return sanctions.person_page(reference)


@app.get("/api/v1/discovery/options")
def discovery_options():
    require_publication()
    return {**discovery.options(), "export_limit": discovery_export.EXPORT_LIMIT}


def discovery_selection(
    q: SearchText = "",
    location: Annotated[str, Query(max_length=120)] = "",
    industry: Annotated[str, Query(pattern=r"^[0-9.]{0,6}$")] = "",
    year: Annotated[int | None, Query(ge=1900, le=2200)] = None,
    turnover_min: Amount = None,
    turnover_max: Amount = None,
    employees_min: Headcount = None,
    employees_max: Headcount = None,
    status: Literal["active", "inactive", "all"] = "active",
    sort: Literal["turnover", "employees", "wage", "name"] = "turnover",
    profitable_3y: bool = False,
    turnover_growing: bool = False,
    employees_growing: bool = False,
    margin_falling: bool = False,
    flag: Literal[
        "",
        "min_wage",
        "ptac_blacklist",
        "ptac_decision",
        "public_benefit",
        "interest_representative",
        "excise",
        "open_vacancies",
    ] = "",
):
    """The discovery filters and sort shared by the list and its CSV export."""
    filters = (
        q,
        location,
        industry,
        year,
        turnover_min,
        turnover_max,
        employees_min,
        employees_max,
    )
    # The official register flag follows the growth signals positionally.
    growth = (profitable_3y, turnover_growing, employees_growing, margin_falling, flag)
    return filters, status, sort, growth


DiscoverySelection = Annotated[tuple, Depends(discovery_selection)]


@app.get("/api/v1/discovery")
def company_discovery(
    selection: DiscoverySelection,
    limit: Annotated[int, Query(ge=1, le=50)] = 25,
    offset: Offset = 0,
):
    require_publication()
    filters, status, sort, growth = selection
    return discovery.discover(*filters, status, sort, limit, offset, *growth)


@app.get("/api/v1/discovery.csv")
def company_discovery_export(selection: DiscoverySelection):
    require_publication()
    filters, status, sort, growth = selection
    total, filename, chunks, close = discovery_export.export(
        *filters, status, sort, *growth
    )
    return StreamingResponse(
        chunks,
        media_type="text/csv; charset=utf-8",
        headers={
            # Built from the validated year and snapshot date only.
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Total-Count": str(total),
            "Cache-Control": "no-store",
        },
        # Releases the connection even when the body is never iterated.
        background=BackgroundTask(close),
    )


@app.get("/api/v1/rankings/options")
def ranking_options():
    require_publication()
    return rankings.options()


@app.get("/api/v1/rankings")
def company_rankings(
    metric: Literal[tuple(rankings.METRICS)] = "turnover",  # type: ignore[valid-type]
    year: Annotated[int | None, Query(ge=1900, le=2200)] = None,
    industry: Annotated[str, Query(pattern=r"^[0-9]{0,2}(?:\.?[0-9]{0,2})$")] = "",
    municipality: Annotated[str, Query(pattern=r"^(?:[0-9]{3})?$")] = "",
    status: Literal["active", "all"] = "active",
    limit: Annotated[int, Query(ge=1, le=rankings.MAX_LIMIT)] = rankings.MAX_LIMIT,
):
    """TOP companies by one metric, with standard competition ranks and cohort coverage."""
    require_publication()
    try:
        return rankings.rank(metric, year, industry, municipality, status, limit)
    except rankings.RankingError as error:
        raise HTTPException(422, str(error)) from None


class ScreeningRequest(BaseModel):
    """One company per entry (registration number or name), as split by the client."""

    lines: list[Annotated[str, StringConstraints(max_length=1000)]] = Field(
        max_length=screening.MAX_ENTRIES
    )
    year: int | None = Field(default=None, ge=1900, le=2200)
    # Entry text -> registration number the user picked among ambiguous candidates.
    choices: dict[
        str, Annotated[str, StringConstraints(pattern=r"^[0-9]{9}(?:[0-9]{2})?$")]
    ] = Field(default_factory=dict, max_length=screening.MAX_COMPANIES)


def _screening_call(function, request):
    require_publication()
    try:
        return function(request.lines, request.year, request.choices)
    except screening.ScreeningError as error:
        raise HTTPException(422, str(error)) from None


@app.post("/api/v1/screening")
def company_screening(request: ScreeningRequest):
    return _screening_call(screening.screen, request)


@app.post("/api/v1/screening.csv")
def company_screening_export(request: ScreeningRequest):
    filename, body = _screening_call(screening.export, request)
    return Response(
        body,
        media_type="text/csv; charset=utf-8",
        # Built from the validated year and snapshot date only.
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@app.get("/api/v1/funding")
def funding_search(
    q: SearchText = "",
    program: Literal["", "1420", "2127", "af"] = "",
    company: CompanyFilter = "",
    role: Literal["", "recipient", "partner", "contractor"] = "",
    limit: Limit = 20,
    offset: Offset = 0,
):
    require_publication()
    return funding.search(q, program, company, role, limit, offset)


@app.get("/api/v1/funding/overview")
def funding_overview_route():
    return funding_overview.overview()


@app.get("/api/v1/funding/{reference}")
def funding_detail(reference: str, limit: Limit = 20, offset: Offset = 0):
    require_publication()
    return funding.detail(reference, limit=limit, offset=offset)


@app.get("/api/v1/procurement")
def procurement_search(
    q: SearchText = "",
    company: CompanyFilter = "",
    role: Literal["all", "buyer", "supplier"] = "all",
    limit: Limit = 20,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
):
    return procurement.search(q, company, role, limit, offset)


for module in (
    map_vector_cadastre,
    map_context_tiles,
    map_vector_environment,
    map_vector_planning,
    map_vector_context,
    map_vector_nature,
    map_vector_summaries,
):
    app.include_router(module.router)
