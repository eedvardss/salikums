/**
 * De minimis (state aid) on the company page: wording and grouping of what /state-aid returns.
 * The API owns filtering (legal persons only, sole traders withheld in company-only mode);
 * nothing here adds these amounts to LAD payments, EU-fund projects or procurement.
 */
export type AidItem = {
  id: string;
  assigned_on: string;
  /** The register publishes no removal date; always null. */
  listed_until: string | null;
  institution: string;
  institution_short: string | null;
  programme: string | null;
  project: string | null;
  amount: number;
  currency: string;
  instrument: string | null;
  regulation_code: string | null;
  regulation: string | null;
};

export type AidProgramme = {
  programme: string | null;
  records: number;
  amount: number;
};

export type AidInstitution = {
  institution: string;
  institution_short: string | null;
  records: number;
  amount: number;
  latest_assigned_on: string;
  programmes: AidProgramme[];
};

export type AidSource = {
  key: string;
  title: string;
  publisher: string;
  dataset_url: string;
  resource_url: string;
  licence_id: string;
  source_modified_at: string | null;
  acquired_at: string;
  published_at: string;
  row_count: number;
  window_start: string | null;
  latest_assigned_on: string | null;
};

export type StateAid = {
  available: boolean;
  registration_number: string;
  total: number;
  amount: number;
  first_assigned_on: string | null;
  latest_assigned_on: string | null;
  years: { year: number; records: number; amount: number }[];
  institutions: AidInstitution[];
  items: AidItem[];
  source: AidSource | null;
  notes: string[];
};

/** Where a visitor can check the figures at the Finance Ministry. */
export const registerUrl = "https://deminimis.fm.gov.lv/public/mekletajs";

/** The provider as the register names it, with the short name first when one is known. */
export const institutionTitle = (item: {
  institution: string;
  institution_short: string | null;
}) =>
  item.institution_short
    ? `${item.institution_short} · ${item.institution}`
    : item.institution;

/** Programme text, or a neutral label when the provider gave none. */
export const programmeTitle = (programme: string | null) =>
  programme || "Programma nav norādīta";

/** A project title only when it adds something to the programme name. */
export const projectTitle = (item: AidItem) =>
  item.project && item.project !== item.programme ? item.project : null;

/** Instrument and regulation as published, e.g. "Galvojums/garantija · Regula 2023/2831". */
export function aidFacts(item: AidItem) {
  return [
    item.instrument,
    item.regulation_code
      ? `Regula ${item.regulation_code}${item.regulation ? ` (${item.regulation.toLowerCase()})` : ""}`
      : item.regulation,
  ].filter(Boolean) as string[];
}

export type YearBar = {
  year: number;
  records: number;
  amount: number;
  /** Width as a share of the largest year, 0–100. */
  width: number;
};

/** One row per calendar year of grant, oldest first, bars sized against the largest. */
export function yearBars(years: StateAid["years"]): YearBar[] {
  const max = Math.max(0, ...years.map((y) => y.amount));
  return [...years]
    .sort((a, b) => a.year - b.year)
    .map((y) => ({
      ...y,
      width: max > 0 && y.amount > 0 ? Math.max(2, (y.amount / max) * 100) : 0,
    }));
}
