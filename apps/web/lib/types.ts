export type WebPresence = {
  website: string;
  icon_url: string | null;
  checked_at: string | null;
  source_url: string;
  phones: { number: string; source_url: string }[];
};
export type Company = {
  registration_number: string;
  name: string;
  status: string;
  address: string | null;
  registered_on: string | null;
  terminated_on?: string | null;
  closed_on?: string | null;
  legal_form?: string | null;
  register?: string | null;
  sepa?: string | null;
  industry?: string | null;
  industry_label?: string | null;
  industry_classification?: string | null;
  raw?: Record<string, unknown>;
};
export type Financial = {
  id: string;
  year: number;
  period_start: string | null;
  period_end: string | null;
  type: string;
  currency: string;
  turnover: number | null;
  profit: number | null;
  profit_after_tax: number | null;
  extraordinary_dividends: number | null;
  assets: number | null;
  equity: number | null;
  employees: number | null;
  cash: number | null;
  current_assets: number | null;
  current_liabilities: number | null;
  liabilities: number | null;
  operating_cash_flow: number | null;
  investing_cash_flow: number | null;
  financing_cash_flow: number | null;
  source: string;
  raw: Record<string, Record<string, unknown>>;
};
export type Person = {
  id: string;
  name: string;
  position?: string;
  representation?: string;
  since?: string;
  effective_from?: string | null;
  registered_on?: string | null;
  ownership_percent?: number | null;
  registration_number?: string | null;
  shares?: number | null;
  nominal_value?: number | null;
  currency?: string;
  nationality?: string;
  kind?: string;
  votes?: number | null;
  raw?: Record<string, unknown>;
};
export type PersonGroup = {
  id: string;
  name: string;
  registration_number: string | null;
  person_ref?: string | null;
  roles: (Person & { source_kind: string })[];
};
export type Profile = {
  web_presence?: WebPresence | null;
  wages?: import("./wages").Wages;
  funding_count?: number | null;
  /** Licence/register records under this exact number; null: none imported. */
  licence_count?: number | null;
  /** Patent Office trademarks and designs linked to this company; null: not imported. */
  ip_rights_count?: number | null;
  /** Currently open NVA vacancies under this exact number; null: not imported. */
  vacancy_count?: number | null;
  /** The employer has had a vacancy at some point; the tab then shows its history. */
  vacancy_history?: boolean;
  /** LAD rural and fisheries support records under this exact number; null: not imported. */
  rural_support_count?: number | null;
  /** VVD permits plus linked EU ETS / E-PRTR installations; null: none imported. */
  environment_count?: number | null;
  /** De minimis (state aid) records under this exact number; null: not imported. */
  state_aid_count?: number | null;
  /** VID, PTAC, IUB and UR register facts under this exact number. */
  register_facts?: import("./register-facts").RegisterFactsOverview | null;
  /** Official sanctions lists are imported; the tab loads its own screening. */
  sanctions_lists?: boolean;
  /** Imported EIS/IUB activity under this exact number; null: not imported. */
  procurement_activity?: {
    open_tenders?: number;
    bids?: number;
    offer_lots?: number;
    /** IUB contract awards that EIS does not publish. */
    awards?: number;
    /** EIS e-catalogue order lines as supplier / as buyer. */
    catalogue_supplier?: number;
    catalogue_buyer?: number;
  } | null;
  /** BIS construction-merchant register entry; null: not registered. */
  construction_register?: { status: string; class: string | null } | null;
  company: Company;
  financials: Financial[];
  people: {
    /** Company-only mode: natural persons are left out of this response. */
    withheld?: boolean;
    groups: PersonGroup[];
    officers: Person[];
    members: Person[];
    beneficial_owners: Person[];
  };
  taxes: {
    year: number;
    total_paid: number | null;
    personal_income_tax: number | null;
    social_insurance: number | null;
    /** IIN and VSAOI withheld: average staff under the wage minimum (or unknown). */
    pay_taxes_withheld?: boolean;
    employees: number | null;
    industry: string | null;
    raw?: Record<string, unknown>;
  }[];
  rating: { value: string; description: string; date: string } | null;
  vat: {
    number: string;
    active: boolean;
    registered_on: string | null;
    excluded_on: string | null;
    raw?: Record<string, unknown>;
  } | null;
  sections: {
    id: string;
    title: string;
    source: string;
    rows: Record<string, unknown>[];
  }[];
  sources: {
    name: string;
    url: string;
    observed_at: string;
    description: string;
  }[];
  coverage: { snapshot_at: string; financial_count: number; notes: string[] };
};
export type Network = {
  depth: number;
  max_depth: number;
  can_expand: boolean;
  truncated: boolean;
  nodes: {
    id: string;
    label: string;
    type: "company" | "person";
    registration_number: string | null;
    person_ref?: string | null;
  }[];
  edges: {
    id: string;
    source: string;
    target: string;
    label: string;
    since: string | null;
  }[];
  notes: string[];
};

export type PersonOverview = {
  professional_matches: import("./professional").DataPage<
    import("./professional").ProfessionalMatch
  >;
  reference: string;
  name: string;
  match_method: "name_mask" | "source_record";
  candidates: {
    total: number;
    limit: number;
    offset: number;
    items: {
      reference: string;
      name: string;
      company_count: number;
      company_name: string;
    }[];
  };
  origin_company: Company;
  company_count: number;
  active_company_count: number;
  role_count: number;
  associations: {
    company: Company;
    is_origin: boolean;
    history: {
      former_names: { name: string; until: string | null }[];
      former_name_count: number;
      reorganizations: {
        source_company_number: string;
        target_company_number: string;
        registered_on: string | null;
        type: string | null;
      }[];
      reorganization_count: number;
    };
    roles: PersonGroup["roles"];
  }[];
  limit: number;
  offset: number;
  snapshot_at: string;
  sources: Profile["sources"];
};
export type PersonSearchItem = {
  reference: string;
  name: string;
  match_method: "name_mask" | "source_record";
  company_count: number;
  role_count: number;
  role_kinds: ("officers" | "members" | "stockholders" | "beneficial_owners")[];
  companies: { registration_number: string; name: string }[];
};
