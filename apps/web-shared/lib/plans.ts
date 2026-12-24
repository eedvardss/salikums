/** Procurements that EU-funded projects plan to announce (/projects/opportunities). */
import type { ProcurementCompany } from "./procurement.ts";
import type { TextFact } from "./text-facts.ts";

export type Plan = {
  id: string;
  subject: string;
  planned_on: string | null;
  date_state: "upcoming" | "date_passed" | "undated";
  procedure: string | null;
  legal_framework: string | null;
  project_number: string;
  project: {
    id: string;
    name: string;
    recipient: ProcurementCompany | null;
  } | null;
  source_url: string;
  source_row: number;
  match_reason: string | null;
};
export type PlanResults = {
  items: Plan[];
  total: number;
  offset: number;
  limit: number;
  has_more: boolean;
  snapshot_at: string;
  source_modified_at: string | null;
  source_url: string;
  coverage_note: string;
  license_id: string;
  as_of: string;
};

export const planPeriods = [
  { value: "upcoming", label: "Turpmāk plānotie" },
  { value: "all", label: "Visi plāna ieraksti" },
  { value: "undated", label: "Bez datuma" },
];

export type PlanFilters = {
  q: string;
  period: string;
  /** Registration number of a company whose projects are listed. */
  company: string;
  /** Id of one project. */
  project: string;
};
export const noPlanFilters: PlanFilters = {
  q: "",
  period: "upcoming",
  company: "",
  project: "",
};

/** Filters from a query string; malformed values are ignored. */
export function parsePlanFilters(query: string): PlanFilters {
  const params = new URLSearchParams(query);
  const period = params.get("period") || "";
  const company = params.get("company") || "";
  const project = params.get("project") || "";
  return {
    q: (params.get("q") || "").slice(0, 200),
    period: planPeriods.some((option) => option.value === period)
      ? period
      : noPlanFilters.period,
    company: /^[0-9]{11}$/.test(company) ? company : "",
    project: /^[a-f0-9]{24}$/.test(project) ? project : "",
  };
}

export function serializePlanFilters(filters: PlanFilters) {
  const params = new URLSearchParams();
  if (filters.q.trim()) params.set("q", filters.q.trim());
  if (filters.period !== noPlanFilters.period)
    params.set("period", filters.period);
  if (filters.company) params.set("company", filters.company);
  if (filters.project) params.set("project", filters.project);
  return params.toString();
}

/** The published fields of the plan entry. */
export const planFacts = (item: Plan): TextFact[] => [
  ["Procedūra", item.procedure || "Nav norādīta"],
  ["Regulējums", item.legal_framework || "Nav norādīts"],
  ["Projekta numurs", item.project_number],
  ["Avota ieraksts", `${item.source_row}. datu ieraksts CSV failā`],
];
