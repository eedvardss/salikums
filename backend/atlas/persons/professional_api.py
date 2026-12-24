"""Professional-register profiles and their unconfirmed matches with UR people."""

from fastapi import APIRouter

from .. import services
from ..core.query_params import Limit, Offset, SearchText
from .professional_models import (
    ProfessionalMatches,
    ProfessionalOverview,
    ProfessionalSearchResult,
)

router = APIRouter()


@router.get("/api/v1/professionals", response_model=ProfessionalSearchResult)
def professionals(q: SearchText = "", limit: Limit = 20, offset: Offset = 0):
    return services.search_professionals(q, limit, offset)


@router.get("/api/v1/professionals/{reference}", response_model=ProfessionalOverview)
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


@router.get(
    "/api/v1/people/{reference}/professional-matches",
    response_model=ProfessionalMatches,
)
def person_professionals(reference: str, limit: Limit = 20, offset: Offset = 0):
    return services.get_professional_matches(reference, limit, offset)
