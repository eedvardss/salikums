"""Read-only stdio MCP tools sharing REST business services.
Run `atlas-mcp`. No import, write, arbitrary SQL or filesystem tools exposed.
"""

from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from . import services
from .core.publication import person_publication_enabled
from .models import PeopleSearchResult, PersonDirectoryResult
from .persons.professional_models import (
    ProfessionalMatches,
    ProfessionalOverview,
    ProfessionalSearchResult,
)

mcp = FastMCP("Company Atlas")


def search_companies(query: str, limit: int = 10):
    """Find Latvian companies by exact registration number or name."""
    return services.search_companies(query, limit)


def search_people(
    query: Annotated[str, Field(max_length=200)],
    limit: Annotated[int, Field(ge=1, le=50)] = 20,
    offset: Annotated[int, Field(ge=0, le=10000)] = 0,
) -> PeopleSearchResult:
    """Find public business-role profiles by name (minimum 3 characters).

    Discovery ignores Latvian accents and token order. Namesakes stay separate;
    counts cover each resolved source group, not an assertion of unique identity.
    Returns safe references and up to three company names, never private evidence.
    """
    return PeopleSearchResult.model_validate(services.search_people(query, limit, offset))


def search_person_directory(
    query: Annotated[str, Field(max_length=200)],
    limit: Annotated[int, Field(ge=1, le=50)] = 20,
    offset: Annotated[int, Field(ge=0, le=10000)] = 0,
) -> PersonDirectoryResult:
    """Search UR business-role and source-specific professional profiles in one ranked page.

    Source records and namesakes stay separate; this directory does not assert
    that profiles sharing a name or employer describe the same person.
    """
    return PersonDirectoryResult.model_validate(
        services.search_person_directory(query, limit, offset)
    )


def get_company(registration_number: str):
    """Read source-aware company facts, financial history, officers (when person data is published) and public registries."""
    return services.get_company(registration_number)


def get_company_relationships(registration_number: str, depth: int = 1):
    """Read up to four relationship levels using existing identity evidence, capped at 120 nodes."""
    return services.get_relationships(registration_number, depth)


def get_person_overview(
    reference: str, limit: int = 20, offset: int = 0, candidate_offset: int = 0
):
    """Read public business roles across companies, anchored by person_ref from company data.

    Main results require name plus matching masked-code evidence, not an official identity assertion.
    Unresolved name candidates are separate and excluded from main counts.
    Returns company/role counts, paginated associations and sources; no personal codes or birth dates.
    """
    return services.get_person(reference, limit, offset, candidate_offset)


def search_professionals(
    query: Annotated[str, Field(max_length=200)],
    limit: Annotated[int, Field(ge=1, le=50)] = 20,
    offset: Annotated[int, Field(ge=0, le=10000)] = 0,
) -> ProfessionalSearchResult:
    """Search source-specific BIS certificate/inspector profiles. Certificates are not global person IDs."""
    return ProfessionalSearchResult.model_validate(
        services.search_professionals(query, limit, offset)
    )


def get_professional_overview(
    reference: str,
    limit: Annotated[int, Field(ge=1, le=50)] = 50,
    affiliation_offset: Annotated[int, Field(ge=0, le=10000)] = 0,
    credential_offset: Annotated[int, Field(ge=0, le=10000)] = 0,
    history_offset: Annotated[int, Field(ge=0, le=10000)] = 0,
) -> ProfessionalOverview:
    """Read published qualifications, explicit employer links and status history from BIS. No inferred UR identity."""
    return ProfessionalOverview.model_validate(
        services.get_professional(
            reference, limit, affiliation_offset, credential_offset, history_offset
        )
    )


def get_person_professional_matches(
    reference: str,
    limit: Annotated[int, Field(ge=1, le=50)] = 20,
    offset: Annotated[int, Field(ge=0, le=10000)] = 0,
) -> ProfessionalMatches:
    """UNCONFIRMED candidates supported by exact name plus explicit shared company. Do not assert same-person identity or include in confirmed company counts."""
    return ProfessionalMatches.model_validate(
        services.get_professional_matches(reference, limit, offset)
    )


COMPANY_TOOLS = (search_companies, get_company, get_company_relationships)
PERSON_TOOLS = (
    search_people,
    search_person_directory,
    get_person_overview,
    search_professionals,
    get_professional_overview,
    get_person_professional_matches,
)
# Company-only mode (no ATLAS_PERSON_PUBLICATION_APPROVED) does not even list the person tools.
for tool in (*COMPANY_TOOLS, *(PERSON_TOOLS if person_publication_enabled() else ())):
    mcp.tool()(tool)


def main():
    mcp.run(transport="stdio")
