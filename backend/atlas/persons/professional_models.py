from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


class ProfessionalSource(BaseModel):
    source_url: str
    source_updated_at: datetime | None
    acquired_at: datetime


class ProfessionalSummary(ProfessionalSource):
    reference: str
    kind: Literal[
        'construction_specialist',
        'construction_inspector',
        'energy_expert',
        'auditor',
        'surveyor',
        'responsible_accountant',
        'livestock_specialist',
    ]
    source_id: str
    name: str
    status: str | None
    issued_on: date | None
    ended_on: date | None


class ProfessionalSearchResult(BaseModel):
    items: list[ProfessionalSummary]
    total: int
    limit: int
    offset: int


class MatchCompany(BaseModel):
    registration_number: str
    name: str


class ProfessionalMatch(ProfessionalSummary):
    match_status: Literal['candidate']
    evidence: list[Literal['exact_name', 'shared_company']]
    shared_company_count: int
    companies: list[MatchCompany]


class ProfessionalMatches(BaseModel):
    items: list[ProfessionalMatch]
    total: int
    limit: int
    offset: int


class Credential(ProfessionalSource):
    id: str
    scope_number: str | None
    scope: str | None
    status: str | None
    issued_on: date | None
    issuer_name: str | None
    issuer_registration_number: str | None
    certificate_status: str | None
    certificate_issued_on: date | None
    valid_until: date | None = None


class Affiliation(ProfessionalSource):
    id: str
    employer_name: str
    employer_country: str | None
    employer_registration_number: str | None
    company_registration_number: str | None
    company_available: bool
    scope_number: str | None
    scope: str | None
    started_on: date | None
    ended_on: date | None


class StatusEntry(ProfessionalSource):
    id: str
    kind: str
    scope_number: str | None
    scope: str | None
    status: str | None
    changed_on: date | None
    decision_on: date | None


class CredentialPage(BaseModel):
    items: list[Credential]
    total: int
    limit: int
    offset: int


class AffiliationPage(BaseModel):
    items: list[Affiliation]
    total: int
    limit: int
    offset: int


class StatusPage(BaseModel):
    items: list[StatusEntry]
    total: int
    limit: int
    offset: int


class ProfessionalOverview(BaseModel):
    profile: ProfessionalSummary
    credentials: CredentialPage
    affiliations: AffiliationPage
    status_history: StatusPage
