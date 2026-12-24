"""People in UR business roles and the combined person directory."""

from fastapi import APIRouter

from .. import services
from ..core.query_params import Limit, Offset, SearchText
from ..models import PeopleSearchResult, PersonDirectoryResult, PersonOverview
from ..sanctions import service as sanctions_service

router = APIRouter()


@router.get("/api/v1/people", response_model=PeopleSearchResult)
def people_search(q: SearchText = "", limit: Limit = 20, offset: Offset = 0):
    return services.search_people(q, limit, offset)


@router.get("/api/v1/person-directory", response_model=PersonDirectoryResult)
def person_directory(q: SearchText = "", limit: Limit = 20, offset: Offset = 0):
    return services.search_person_directory(q, limit, offset)


@router.get("/api/v1/people/{reference}", response_model=PersonOverview)
def person_overview(
    reference: str, limit: Limit = 20, offset: Offset = 0, candidate_offset: Offset = 0
):
    return services.get_person(reference, limit, offset, candidate_offset)


@router.get("/api/v1/people/{reference}/sanctions")
def person_sanctions(reference: str):
    """Only UR-recorded sanctions links of this person's register roles; never name-only matches."""
    return sanctions_service.person_page(reference)
