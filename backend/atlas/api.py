"""The REST application: middleware, error responses and the routers of every domain."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from . import status_api, warmup
from .addresses import api as addresses_api
from .companies import api as companies_api
from .companies import discovery_api, insights_api, universal_search
from .companies.profile import CompanyNotFound
from .core import log_privacy
from .core.publication import PublicationUnavailable
from .funding import api as funding_api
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
    energy_certificates,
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
from .persons import api as persons_api
from .persons import professional_api
from .persons.presentation import PersonNotFound
from .persons.professional_service import ProfessionalNotFound
from .procurement import api as procurement_api
from .procurement import documents_api as procurement_documents_api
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


@app.exception_handler(CompanyNotFound)
async def missing_company(request, exc):
    return _error(404, "Uzņēmums nav atrasts.")


@app.exception_handler(SQLAlchemyError)
async def database_unavailable(request, exc):
    logging.getLogger(__name__).exception("Database request failed", exc_info=exc)
    return _error(503, "Dati īslaicīgi nav pieejami. Lūdzu, mēģiniet vēlreiz.")


# Registration order is route-matching order.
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
    energy_certificates,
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
    professional_api,
    status_api,
    companies_api,
    persons_api,
    discovery_api,
    funding_api,
    procurement_documents_api,
    vector_cadastre,
    context_tiles,
    vector_environment,
    vector_planning,
    vector_context,
    vector_nature,
    vector_summaries,
):
    app.include_router(module.router)
