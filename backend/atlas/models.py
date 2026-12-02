"""Public API response contracts; source-specific records stay explicit JSON objects."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .persons.professional_models import ProfessionalMatches, ProfessionalSummary


class PublicModel(BaseModel):
    model_config = ConfigDict(extra="allow")


class CompanySummary(PublicModel):
    registration_number: str
    name: str
    status: Literal["active", "inactive"]
    address: str | None
    registered_on: str | None


class Company(CompanySummary):
    terminated_on: str | None
    closed_on: str | None
    legal_form: str | None
    register_name: str | None = Field(alias="register")
    sepa: str | None
    industry: str | None
    raw: dict[str, Any]


class SearchResult(BaseModel):
    items: list[CompanySummary]
    total: int
    limit: int
    offset: int
    # "similar": nothing contained the query, so these are the most similar names (typo tolerance).
    match: Literal["exact", "similar"] = "exact"


class PersonSearchCompany(BaseModel):
    registration_number: str
    name: str


class PersonSearchItem(BaseModel):
    reference: str
    name: str
    match_method: Literal['name_mask', 'source_record']
    company_count: int
    role_count: int
    role_kinds: list[Literal['officers', 'members', 'stockholders', 'beneficial_owners']]
    companies: list[PersonSearchCompany] = Field(max_length=3)


class PeopleSearchResult(BaseModel):
    items: list[PersonSearchItem]
    total: int
    limit: int
    offset: int


class PersonDirectoryPerson(PersonSearchItem):
    # Associated source records, not additional verified roles or companies.
    professional_match_count: int = 0
    professional_match_kinds: list[str] = Field(default_factory=list)


class PersonDirectoryResult(BaseModel):
    items: list[PersonDirectoryPerson | ProfessionalSummary]
    total: int
    limit: int
    offset: int


class Financial(PublicModel):
    id: str
    year: int
    period_start: str | None
    period_end: str | None
    type: str
    currency: str
    turnover: float | None
    profit: float | None
    profit_after_tax: float | None = None
    extraordinary_dividends: float | None = None
    assets: float | None
    equity: float | None
    employees: float | None
    cash: float | None
    current_assets: float | None
    current_liabilities: float | None
    liabilities: float | None
    operating_cash_flow: float | None
    investing_cash_flow: float | None
    financing_cash_flow: float | None
    source: str
    raw: dict[str, dict[str, Any]]


class Officer(PublicModel):
    id: str
    name: str
    position: str | None
    representation: str | None
    since: str | None
    raw: dict[str, Any]


class Member(PublicModel):
    id: str
    name: str
    registration_number: str | None
    shares: float | None
    nominal_value: float | None
    currency: str | None
    since: str | None
    kind: str
    raw: dict[str, Any]


class BeneficialOwner(PublicModel):
    id: str
    name: str
    nationality: str | None
    since: str | None
    raw: dict[str, Any]


class PersonGroup(BaseModel):
    id: str
    name: str
    registration_number: str | None
    person_ref: str | None = None
    match_method: Literal["name_mask", "source_record"] = "source_record"
    roles: list[dict[str, Any]]


class People(BaseModel):
    # True in company-only mode: natural persons are left out of this response.
    withheld: bool = False
    groups: list[PersonGroup]
    officers: list[Officer]
    members: list[Member]
    beneficial_owners: list[BeneficialOwner]


class Tax(PublicModel):
    year: int
    total_paid: float | None
    personal_income_tax: float | None
    social_insurance: float | None
    # IIN and VSAOI withheld: average staff under the wage minimum (or unknown).
    pay_taxes_withheld: bool = False
    employees: float | None
    industry: str | None
    raw: dict[str, Any]


class WagePoint(BaseModel):
    period: str
    period_kind: Literal['annual', 'quarter']
    year: int
    quarter: int | None
    period_start: str
    period_end: str
    months: Literal[3, 12]
    estimated_monthly_gross_eur: float | None
    # Approximate net of the same estimate under that year's rules; None without an estimate.
    estimated_monthly_net_eur: float | None = None
    net_rules: dict | None = None
    status: Literal[
        'estimated',
        'small_group',
        'invalid_employees',
        'missing_contributions',
        'negative_contributions',
        'zero_contributions',
        'imprecise_contributions',
        'unsupported_year',
        'conflicting_records',
    ]
    employees: float | None
    # Headcount below which the estimate is hidden (ATLAS_WAGE_MIN_EMPLOYEES).
    minimum_employees: int = 3
    social_insurance_paid_eur: float | None
    standard_contribution_rate: float | None
    change_from: str | None
    change_amount_eur: float | None
    change_percent: float | None
    source: str
    source_url: str
    source_observed_at: str | None
    snapshot_at: str
    method: Literal['vid_vsaoi_standard_rate']
    method_source_url: str


class WageHistory(BaseModel):
    latest: WagePoint | None = None
    history: list[WagePoint] = Field(default_factory=list)
    invalid_period_records: int = 0


class Source(BaseModel):
    name: str
    url: str
    observed_at: str
    description: str


class Section(BaseModel):
    id: str
    title: str
    source: str
    rows: list[dict[str, Any]]


class Coverage(BaseModel):
    snapshot_at: str
    financial_count: int
    notes: list[str]


class Rating(BaseModel):
    value: str | None
    description: str | None
    date: str | None


class Vat(PublicModel):
    number: str
    active: bool
    registered_on: str | None
    excluded_on: str | None
    raw: dict[str, Any]


class CompanyOverview(BaseModel):
    web_presence: dict | None = None
    funding_count: int | None = None
    # PTAC and future register records under this exact number; None: not imported.
    licence_count: int | None = None
    # Trademarks and designs linked to this company; None: registers not imported.
    ip_rights_count: int | None = None
    # LAD rural and fisheries support records under this exact number; None: not imported.
    rural_support_count: int | None = None
    # VVD permits plus linked emission installations under this exact number; None: not imported.
    environment_count: int | None = None
    # De minimis (state aid) records under this exact number; None: not imported.
    state_aid_count: int | None = None
    # Official register facts (VID, PTAC, IUB, UR lists) under this exact number.
    register_facts: dict | None = None
    # Currently open NVA vacancies under this exact number; None: not imported.
    vacancy_count: int | None = None
    # True when the employer has ever had a vacancy in the imported sources (the tab then shows its history).
    vacancy_history: bool = False
    # True when official sanctions lists are imported (see /companies/{id}/sanctions).
    sanctions_lists: bool = False
    # Open tenders as buyer, bid procurements and lots with offer counts; None: not imported.
    procurement_activity: dict | None = None
    # BIS construction-merchant register status and class; None: not a registered merchant.
    construction_register: dict | None = None
    company: Company
    financials: list[Financial]
    people: People
    taxes: list[Tax]
    wages: WageHistory = Field(default_factory=WageHistory)
    rating: Rating | None
    vat: Vat | None
    sections: list[Section]
    sources: list[Source]
    coverage: Coverage


class GraphNode(BaseModel):
    id: str
    label: str
    type: Literal["company", "person"]
    registration_number: str | None
    person_ref: str | None = None


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    label: str
    since: str | None


class Relationships(BaseModel):
    depth: int = 1
    max_depth: int = 4
    can_expand: bool = False
    truncated: bool = False
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    notes: list[str]


class CompanyFormerName(BaseModel):
    name: str
    until: str | None


class CompanyReorganization(BaseModel):
    source_company_number: str
    target_company_number: str
    registered_on: str | None
    type: str | None


class PersonCompanyHistory(BaseModel):
    former_names: list[CompanyFormerName] = Field(default_factory=list)
    former_name_count: int = 0
    reorganizations: list[CompanyReorganization] = Field(default_factory=list)
    reorganization_count: int = 0


class PersonRole(BaseModel):
    effective_from: str | None = None
    registered_on: str | None = None
    ownership_percent: float | None = None
    id: str
    source_kind: Literal["officers", "members", "stockholders", "beneficial_owners"]
    name: str
    position: str | None
    representation: str | None
    since: str | None
    shares: float | None
    nominal_value: float | None
    currency: str | None
    nationality: str | None
    votes: float | None
    updated_at: str | None
    raw: dict[str, Any]


class PersonAssociation(BaseModel):
    history: PersonCompanyHistory = Field(default_factory=PersonCompanyHistory)
    company: CompanySummary
    is_origin: bool
    roles: list[PersonRole]


class PersonCandidate(BaseModel):
    reference: str
    name: str
    company_count: int
    company_name: str


class PersonCandidates(BaseModel):
    items: list[PersonCandidate]
    total: int
    limit: int
    offset: int


class PersonOverview(BaseModel):
    reference: str
    name: str
    match_method: Literal["name_mask", "source_record"]
    candidates: PersonCandidates
    professional_matches: ProfessionalMatches
    origin_company: CompanySummary
    company_count: int
    role_count: int
    active_company_count: int
    associations: list[PersonAssociation]
    limit: int
    offset: int
    snapshot_at: str
    sources: list[Source]
