/**
 * Company discovery (/companies): the filters kept in the URL.
 * The API validates and applies them; this module only reads and writes links.
 */
import type { WebPresence } from "./types";
import type { WagePoint } from "./wages";

export const discoveryFields = [
  "q",
  "location",
  "industry",
  "year",
  "turnover_min",
  "turnover_max",
  "employees_min",
  "employees_max",
  "status",
  "flag",
  "sort",
] as const;
export type DiscoveryField = (typeof discoveryFields)[number];
/** Form values as typed; empty means no filter. */
export type DiscoveryFilters = Record<DiscoveryField, string>;

/** Offsets the API accepts; later results need narrower filters. */
export const maximumDiscoveryOffset = 10000;

const sortOrders = ["turnover", "employees", "wage"];
/** Left out of links, so a shared link carries only what was changed. */
const defaultValues: Partial<DiscoveryFilters> = {
  status: "active",
  sort: "turnover",
};

// Older saved links may still carry the retired signal filters or request
// alphabetical sorting; both are dropped.
const retiredSignals = [
  "profitable_3y",
  "turnover_growing",
  "employees_growing",
  "margin_falling",
];

/** The query without retired filters; its offset goes with them. */
export function supportedDiscoveryQuery(query: string) {
  const next = new URLSearchParams(query);
  for (const signal of retiredSignals) {
    if (next.has(signal)) next.delete("offset");
    next.delete(signal);
  }
  const sort = next.get("sort");
  if (sort !== null && !sortOrders.includes(sort)) {
    next.delete("sort");
    next.delete("offset");
  }
  return next.toString();
}

export function parseDiscoveryQuery(query: string) {
  const params = new URLSearchParams(query);
  const valueOf = (field: DiscoveryField) => {
    const value = params.get(field) || "";
    const supported = field !== "sort" || sortOrders.includes(value);
    return (supported && value) || defaultValues[field] || "";
  };
  return Object.fromEntries(
    discoveryFields.map((field) => [field, valueOf(field)]),
  ) as DiscoveryFilters;
}

/** A link's query: fixed field order, defaults and the offset omitted. */
export function discoveryQuery(filters: DiscoveryFilters) {
  const params = new URLSearchParams();
  for (const field of discoveryFields)
    if (filters[field] && filters[field] !== defaultValues[field])
      params.set(field, filters[field]);
  return params.toString();
}

const startsAfterEnd = (start: string, end: string) =>
  start !== "" && end !== "" && Number(start) > Number(end);

export const hasInvalidRange = (filters: DiscoveryFilters) =>
  startsAfterEnd(filters.turnover_min, filters.turnover_max) ||
  startsAfterEnd(filters.employees_min, filters.employees_max);

/** The fields behind the "Filtri" button: neither the search text nor the order. */
export const panelFields = discoveryFields.filter(
  (field) => field !== "q" && field !== "sort",
);

/** The orders and register statuses the list offers. */
export const discoverySortOptions = [
  { value: "turnover", label: "Pēc apgrozījuma" },
  { value: "employees", label: "Pēc darbinieku skaita" },
  { value: "wage", label: "Pēc vidējās algas" },
];
export const discoveryStatusOptions = [
  { value: "active", label: "Aktīvie" },
  { value: "inactive", label: "Neaktīvie" },
  { value: "all", label: "Visi statusi" },
];

export type DiscoveredCompany = {
  web_presence?: WebPresence | null;
  registration_number: string;
  name: string;
  address: string | null;
  industry: string | null;
  status: string;
  turnover: number | null;
  employees: number | null;
  wage_estimate: WagePoint | null;
};

/** The line under a company's name: where it is, its industry and whether it has closed. */
export const companyContext = (company: DiscoveredCompany) =>
  [
    company.address || company.registration_number,
    company.industry && `NACE ${company.industry}`,
    company.status === "inactive" && "Neaktīvs",
  ]
    .filter(Boolean)
    .join(" · ");
