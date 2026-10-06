import csv
import io
import re
from typing import Literal
from . import discovery, funding
from fastapi import FastAPI, Query, Response
from sqlalchemy.exc import SQLAlchemyError
from . import services
from .publication import PublicationUnavailable, require_publication

app=FastAPI(title="Company Atlas API",version="0.1.0",description="Public-source Latvian company research. Source-aware figures; missing values remain null.")

from .universal_search import router as search_router
app.include_router(search_router)
from .insights_api import router as insights_router
app.include_router(insights_router)
from .opportunity_api import router as opportunity_router
app.include_router(opportunity_router)
from .map_api import router as map_router
app.include_router(map_router)
from .map_imagery import router as imagery_router
app.include_router(imagery_router)
from .map_photo import router as photo_router
app.include_router(photo_router)
from .map_basemap import router as basemap_router
app.include_router(basemap_router)
from .map_reality import router as reality_router
app.include_router(reality_router)
from .map_nature import router as nature_router
app.include_router(nature_router)
from .map_environment import router as environment_router
app.include_router(environment_router)
from .map_property_layers import router as property_layers_router
app.include_router(property_layers_router)
from .map_property_tiles import router as property_points_router
app.include_router(property_points_router)
from .map_cadastre import router as cadastre_router
app.include_router(cadastre_router)
from .map_property_context import router as property_context_router
app.include_router(property_context_router)
from .map_utilities import router as utilities_router
app.include_router(utilities_router)
from .map_cadastral_profile import router as cadastral_profile_router
app.include_router(cadastral_profile_router)
from .map_market import router as market_router
app.include_router(market_router)
from .map_prices import router as prices_router
app.include_router(prices_router)
from .map_mobility import router as mobility_router
app.include_router(mobility_router)
from .map_community import router as community_router
app.include_router(community_router)
from .map_walk import router as walk_router
app.include_router(walk_router)
from .map_internet import router as internet_router
app.include_router(internet_router)
from .map_planning import router as planning_router
app.include_router(planning_router)

from .company_web_publication import router as company_web_router, lookup as company_web_lookup
app.include_router(company_web_router)

from .models import SearchResult, CompanyOverview, Relationships, PersonOverview, PeopleSearchResult, PersonDirectoryResult
from .professional_models import ProfessionalSearchResult, ProfessionalOverview, ProfessionalMatches

@app.exception_handler(PublicationUnavailable)
async def publication_not_enabled(request,exc):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=503,content={"detail":"Datu publicēšana šajā pakalpojumā vēl nav iespējota."},headers={"Cache-Control":"no-store"})

@app.exception_handler(services.ProfessionalNotFound)
async def missing_professional(request, exc):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=404, content={"detail": "Profesionālais ieraksts nav atrasts."})

@app.get("/api/v1/professionals", response_model=ProfessionalSearchResult)
def professionals(q:str=Query(default="",max_length=200),limit:int=Query(default=20,ge=1,le=50),offset:int=Query(default=0,ge=0,le=10000)):
    return services.search_professionals(q,limit,offset)

@app.get("/api/v1/professionals/{reference}", response_model=ProfessionalOverview)
def professional(reference:str,limit:int=Query(default=50,ge=1,le=50),affiliation_offset:int=Query(default=0,ge=0,le=10000),credential_offset:int=Query(default=0,ge=0,le=10000),history_offset:int=Query(default=0,ge=0,le=10000)):
    return services.get_professional(reference,limit,affiliation_offset,credential_offset,history_offset)

@app.get("/api/v1/people/{reference}/professional-matches", response_model=ProfessionalMatches)
def person_professionals(reference:str,limit:int=Query(default=20,ge=1,le=50),offset:int=Query(default=0,ge=0,le=10000)):
    return services.get_professional_matches(reference,limit,offset)

@app.exception_handler(services.PersonNotFound)
async def missing_person(request,exc):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=404,content={"detail":"Personas ieraksts nav atrasts."})

@app.exception_handler(services.CompanyNotFound)
async def missing_company(request,exc):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=404,content={"detail":"Uzņēmums nav atrasts."})

@app.exception_handler(SQLAlchemyError)
async def database_unavailable(request,exc):
    import logging
    logging.getLogger(__name__).exception("Database request failed",exc_info=exc)
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=503,content={"detail":"Dati īslaicīgi nav pieejami. Lūdzu, mēģiniet vēlreiz."})

@app.get("/api/v1/health")
def health(): return services.health()

@app.get("/health",include_in_schema=False)
def health_alias(): return services.health()

@app.get("/api/v1/sources")
def source_status():
    require_publication()
    from .db import engine
    with engine().connect() as conn:
        data=services.snapshot(conn)
    return {"snapshot_at":data['observed_at'].isoformat(),"sources":data['sources'],"counts":data['counts']}

@app.get("/api/v1/companies",response_model=SearchResult)
def search(q:str=Query(default="",max_length=200),limit:int=Query(default=20,ge=1,le=50),offset:int=Query(default=0,ge=0,le=10000)):
    return services.search_companies(q,limit,offset)

@app.get("/api/v1/companies/{registration_number}/relationships",response_model=Relationships)
def relationships(registration_number:str,depth:int=Query(default=1,ge=1,le=4)):
    return services.get_relationships(registration_number,depth)

@app.get("/api/v1/companies/{registration_number}/financials.csv")
def financial_export(registration_number:str):
    detail=services.get_company(registration_number)
    fields=["year","period_start","period_end","type","currency","turnover","profit","profit_after_tax","extraordinary_dividends","assets","equity","employees","cash","current_assets","current_liabilities","liabilities","operating_cash_flow","investing_cash_flow","financing_cash_flow"]
    output=io.StringIO();writer=csv.DictWriter(output,fields,extrasaction="ignore");writer.writeheader()
    for row in detail["financials"]: writer.writerow(row)
    # Known company registration number from storage, not an arbitrary header value.
    filename=detail["company"]["registration_number"]
    if not filename.isalnum(): filename="company"
    return Response("\ufeff"+output.getvalue(),media_type="text/csv; charset=utf-8",headers={"Content-Disposition":f'attachment; filename="{filename}-financials.csv"'})

@app.get("/api/v1/companies/{registration_number}/competitors")
def industry_comparison(registration_number:str, year:int=Query(ge=1900,le=2200),
    scope:Literal['class','division']='class', sort:Literal['turnover','profit_after_tax','margin','employees']='turnover',
    direction:Literal['asc','desc']='desc', similar:bool=False, offset:int=Query(default=0,ge=0,le=10000)):
    from .competitors import load
    require_publication()
    if not re.fullmatch(r'\d{11}', registration_number):
        from fastapi import HTTPException
        raise HTTPException(422,'Nederīgs reģistrācijas numurs.')
    result=load(registration_number,year,scope,sort,direction,similar,offset)
    if result is None: raise services.CompanyNotFound(registration_number)
    return result

@app.get("/api/v1/companies/{registration_number}/address")
def company_address(registration_number:str, limit:int=Query(default=10,ge=1,le=50),
    offset:int=Query(default=0,ge=0,le=100000)):
    from .address_context import get_company_address
    require_publication()
    return get_company_address(registration_number,limit,offset)

@app.get("/api/v1/companies/{registration_number}",response_model=CompanyOverview)
def overview(registration_number:str):
    result=services.get_company(registration_number)
    result["web_presence"]=company_web_lookup(registration_number)
    return result

@app.get("/api/v1/people",response_model=PeopleSearchResult)
def people_search(q:str=Query(default="",max_length=200),limit:int=Query(default=20,ge=1,le=50),offset:int=Query(default=0,ge=0,le=10000)):
    return services.search_people(q,limit,offset)

@app.get("/api/v1/person-directory",response_model=PersonDirectoryResult)
def person_directory(q:str=Query(default="",max_length=200),limit:int=Query(default=20,ge=1,le=50),offset:int=Query(default=0,ge=0,le=10000)):
    return services.search_person_directory(q,limit,offset)

@app.get("/api/v1/people/{reference}",response_model=PersonOverview)
def person_overview(reference:str,limit:int=Query(default=20,ge=1,le=50),offset:int=Query(default=0,ge=0,le=10000),candidate_offset:int=Query(default=0,ge=0,le=10000)):
    return services.get_person(reference,limit,offset,candidate_offset)


@app.get("/api/v1/discovery/options")
def discovery_options():
    require_publication()
    return discovery.options()

@app.get("/api/v1/discovery")
def company_discovery(q:str=Query(default="",max_length=200),location:str=Query(default="",max_length=120),
    industry:str=Query(default="",pattern=r"^[0-9.]{0,6}$"),year:int|None=Query(default=None,ge=1900,le=2200),
    turnover_min:float|None=Query(default=None,ge=0,le=1e15,allow_inf_nan=False),turnover_max:float|None=Query(default=None,ge=0,le=1e15,allow_inf_nan=False),
    employees_min:float|None=Query(default=None,ge=0,le=1e8,allow_inf_nan=False),employees_max:float|None=Query(default=None,ge=0,le=1e8,allow_inf_nan=False),
    status:Literal['active','inactive','all']='active',sort:Literal['turnover','employees','wage','name']='turnover',
    limit:int=Query(default=25,ge=1,le=50),offset:int=Query(default=0,ge=0,le=10000),
    profitable_3y:bool=False,turnover_growing:bool=False,employees_growing:bool=False,margin_falling:bool=False):
    require_publication()
    return discovery.discover(q,location,industry,year,turnover_min,turnover_max,employees_min,employees_max,status,sort,limit,offset,
                             profitable_3y,turnover_growing,employees_growing,margin_falling)

@app.get("/api/v1/funding")
def funding_search(q:str=Query(default="",max_length=200),program:Literal['','1420','2127','af']='',
    company:str=Query(default="",pattern=r"^(?:[0-9]{11})?$"),role:Literal['','recipient','partner','contractor']='',
    limit:int=Query(default=20,ge=1,le=50),offset:int=Query(default=0,ge=0,le=10000)):
    require_publication(person=True)
    return funding.search(q,program,company,role,limit,offset)

@app.get("/api/v1/funding/{reference}")
def funding_detail(reference:str,limit:int=Query(default=20,ge=1,le=50),offset:int=Query(default=0,ge=0,le=10000)):
    require_publication(person=True)
    return funding.detail(reference,limit=limit,offset=offset)

@app.get("/api/v1/procurement")
def procurement_search(q:str=Query(default="",max_length=200),
    company:str=Query(default="",pattern=r"^(?:[0-9]{11})?$"),
    role:Literal['all','buyer','supplier']='all',
    limit:int=Query(default=20,ge=1,le=50),offset:int=Query(default=0,ge=0,le=100000)):
    from .procurement import search
    return search(q,company,role,limit,offset)

from .map_vector_cadastre import router as map_vector_cadastre_router
app.include_router(map_vector_cadastre_router)

from .map_context_tiles import router as map_context_tiles_router
app.include_router(map_context_tiles_router)

from .map_vector_environment import router as map_vector_environment_router
app.include_router(map_vector_environment_router)

from .map_vector_planning import router as map_vector_planning_router
app.include_router(map_vector_planning_router)

from .map_vector_context import router as map_vector_context_router
app.include_router(map_vector_context_router)

from .map_vector_nature import router as map_vector_nature_router
app.include_router(map_vector_nature_router)

from .map_vector_summaries import router as map_vector_summaries_router
app.include_router(map_vector_summaries_router)
