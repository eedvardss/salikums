import csv
import io
import logging
import re
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.background import BackgroundTask

from . import services, warmup
from .addresses import api as addresses_api
from .addresses.context import get_company_address
from .companies import (
    discovery,
    discovery_export,
    insights_api,
    rankings,
    register_facts,
    universal_search,
)
from .companies.competitors import load as load_competitors
from .companies.industry_ratios import load as load_industry_ratios
from .core import log_privacy
from .core.db import engine
from .core.publication import PublicationUnavailable, require_publication
from .core.registration_numbers import COMPANY_NUMBER
from .funding import deminimis, lad_support
from .funding import overview as funding_overview
from .funding import projects as funding_projects
from .jobs import vacancies
from .maps import basemap, photo
from .maps.context import environment as context_environment
from .maps.context import gateway, internet, relief, utilities, water_arrears
from .maps.context import nature as context_nature
from .maps.context import planning as context_planning
from .maps.context import tiles as context_tiles
from .maps.georiga import layers as georiga_layers
from .maps.georiga import layers_3d, reality
from .maps.mobility import community, departures, parcel_lockers, transit, walk
from .maps.realestate import (
    cadastral_details,
    cadastral_profile,
    construction_cases,
    forest_stands,
    prices,
)
from .maps.realestate import cadastre as realestate_cadastre
from .maps.realestate import context as realestate_context
from .maps.realestate import deals as realestate_deals
from .maps.realestate import layers as realestate_layers
from .maps.realestate import market as realestate_market
from .maps.realestate import risks as realestate_risks
from .maps.realestate import tiles as realestate_tiles
from .maps.vector import cadastre as vector_cadastre
from .maps.vector import context as vector_context
from .maps.vector import environment as vector_environment
from .maps.vector import nature as vector_nature
from .maps.vector import planning as vector_planning
from .maps.vector import summaries as vector_summaries
from .models import (
    CompanyOverview,
    PeopleSearchResult,
    PersonDirectoryResult,
    PersonOverview,
    Relationships,
    SearchResult,
)
from .persons.presentation import PersonNotFound
from .persons.professional_models import (
    ProfessionalMatches,
    ProfessionalOverview,
    ProfessionalSearchResult,
)
from .persons.professional_service import ProfessionalNotFound
from .procurement import api as procurement_api
from .procurement import documents as procurement_documents
from .registers import environment as registers_environment
from .registers import ip_rights, licences
from .sanctions import service as sanctions_service
from .webpresence import publication as webpresence_publication

# Search text travels in query strings; keep it out of the access log.
log_privacy.install()

@asynccontextmanager
async def lifespan(_app):
    warmup.start()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Company Atlas API",
    version="0.1.0",
    description="Public-source Latvian company research. Source-aware figures; missing values remain null.",
)
# JSON and CSV shrink ~20x; level 6 is within 5% of level 9 at half the CPU. Starlette leaves
# images, archives, streams and already-encoded bodies alone.
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)

# Registration order is route-matching order; the explicit company routes below
# sit between these routers and the vector-tile routers, as they always have.
for module in (
    universal_search,
    insights_api,
    procurement_api,
    addresses_api,
    photo,
    basemap,
    relief,
    reality,
    context_nature,
    context_environment,
    realestate_layers,
    realestate_tiles,
    realestate_cadastre,
    realestate_context,
    realestate_deals,
    realestate_risks,
    forest_stands,
    utilities,
    water_arrears,
    cadastral_profile,
    cadastral_details,
    realestate_market,
    prices,
    transit,
    parcel_lockers,
    community,
    construction_cases,
    departures,
    walk,
    internet,
    context_planning,
    gateway,
    georiga_layers,
    layers_3d,
    webpresence_publication,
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
    if not re.fullmatch(r"[0-9]{11}", registration_number):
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
    if not re.fullmatch(r"[0-9]{11}", registration_number):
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
    if not re.fullmatch(COMPANY_NUMBER, registration_number):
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
    if not re.fullmatch(COMPANY_NUMBER, registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return ip_rights.company_rights(registration_number, kind, status, limit, offset)


@app.get("/api/v1/companies/{registration_number}/rural-support")
def company_rural_support(registration_number: str):
    """LAD rural and fisheries support linked to this exact registration number."""
    if not re.fullmatch(COMPANY_NUMBER, registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return lad_support.company_support(registration_number)


@app.get("/api/v1/companies/{registration_number}/environment")
def company_environment(registration_number: str):
    """VVD permits plus EU ETS / E-PRTR installations linked to this exact registration number."""
    if not re.fullmatch(COMPANY_NUMBER, registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return registers_environment.company_environment(registration_number)


@app.get("/api/v1/companies/{registration_number}/state-aid")
def company_state_aid(registration_number: str):
    """De minimis (state aid) granted to this exact registration number, with source and licence."""
    if not re.fullmatch(COMPANY_NUMBER, registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return deminimis.company_aid(registration_number)


@app.get("/api/v1/companies/{registration_number}/records")
def company_records(registration_number: str):
    """Official register facts (decisions, lists, complaints, statuses) under this number."""
    if not re.fullmatch(COMPANY_NUMBER, registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return register_facts.company_records(registration_number)


@app.get("/api/v1/companies/{registration_number}/vacancies")
def company_vacancies(registration_number: str):
    """Open NVA vacancies of this employer and its open-vacancy count per month."""
    if not re.fullmatch(COMPANY_NUMBER, registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return vacancies.company_vacancies(registration_number)


@app.get("/api/v1/companies/{registration_number}/sanctions")
def company_sanctions(registration_number: str):
    """The company and its UR role holders screened against the imported sanctions lists."""
    if not re.fullmatch(COMPANY_NUMBER, registration_number):
        raise HTTPException(422, "Nederīgs reģistrācijas numurs.")
    return sanctions_service.company_sanctions(registration_number)


@app.get("/api/v1/companies/{registration_number}", response_model=CompanyOverview)
def overview(registration_number: str):
    result = services.get_company(registration_number)
    result["web_presence"] = webpresence_publication.lookup(registration_number)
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
    return sanctions_service.person_page(reference)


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
    return funding_projects.search(q, program, company, role, limit, offset)


@app.get("/api/v1/funding/overview")
def funding_overview_route():
    return funding_overview.overview()


@app.get("/api/v1/funding/{reference}")
def funding_detail(reference: str, limit: Limit = 20, offset: Offset = 0):
    require_publication()
    return funding_projects.detail(reference, limit=limit, offset=offset)


@app.get("/api/v1/procurement")
def procurement_search(
    q: SearchText = "",
    company: CompanyFilter = "",
    role: Literal["all", "buyer", "supplier"] = "all",
    limit: Limit = 20,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
):
    return procurement_documents.search(q, company, role, limit, offset)


for module in (
    vector_cadastre,
    context_tiles,
    vector_environment,
    vector_planning,
    vector_context,
    vector_nature,
    vector_summaries,
):
    app.include_router(module.router)
