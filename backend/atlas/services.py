"""Reusable business services for REST and MCP: every entry point applies its publication gate.

Company services check their own gate, because company-only mode changes what they
return; person services are gated here, in front of the ``persons`` package.
"""

from .companies.profile import get_company, get_financials
from .companies.relationship_network import get_relationships
from .companies.search import search_companies
from .core.db import engine
from .core.publication import require_publication
from .core.snapshot import snapshot
from .persons.discovery import search_person_directory as _search_person_directory
from .persons.professional_service import get_professional as _get_professional
from .persons.professional_service import (
    get_professional_matches as _get_professional_matches,
)
from .persons.professional_service import search_professionals as _search_professionals
from .persons.search import search_people as _search_people
from .persons.service import get_person as _get_person

__all__ = [
    "get_company",
    "get_financials",
    "get_person",
    "get_professional",
    "get_professional_matches",
    "get_relationships",
    "health",
    "search_companies",
    "search_people",
    "search_person_directory",
    "search_professionals",
]


def health():
    with engine().connect() as conn:
        s = snapshot(conn)
    return {
        "status": "ok",
        "companies": s["counts"]["companies"],
        "snapshot_at": s["observed_at"].isoformat(),
    }


def search_people(q, limit=20, offset=0):
    require_publication(person=True)
    return _search_people(q, limit, offset)


def get_person(reference, limit=20, offset=0, candidate_offset=0):
    # This response includes professional_matches even for a UR role profile.
    require_publication(person=True, professional=True)
    return _get_person(reference, limit, offset, candidate_offset)


def search_person_directory(q, limit=20, offset=0):
    # Directory results combine UR roles with professional profiles and matches.
    require_publication(person=True, professional=True)
    return _search_person_directory(q, limit, offset)


def search_professionals(q, limit=20, offset=0):
    require_publication(person=True, professional=True)
    return _search_professionals(q, limit, offset)


def get_professional(
    reference, limit=50, affiliation_offset=0, credential_offset=0, history_offset=0
):
    require_publication(person=True, professional=True)
    return _get_professional(
        reference, limit, affiliation_offset, credential_offset, history_offset
    )


def get_professional_matches(reference, limit=20, offset=0):
    require_publication(person=True, professional=True)
    return _get_professional_matches(reference, limit, offset)
