/** Open tenders (/procurement/tenders): the filters kept in the URL. */
import type { TenderDue } from "./procurement.ts";

/** Days left until the deadline, [from, to] inclusive; null is open-ended. */
export const dueWindows: Record<TenderDue, [number, number | null]> = {
  "1": [0, 1],
  "7": [2, 7],
  "14": [8, 14],
  later: [15, null],
};
export const tenderValueLabels = {
  published: "Publicēta",
  "1m": "Virs 1 milj. €",
};
export type TenderValueFilter = keyof typeof tenderValueLabels;

export type TenderFilters = {
  q: string;
  /** Two-digit CPV division. */
  cpv: string;
  /** Registration number of the buyer. */
  buyer: string;
  /** Registration number of a company whose matching tenders are listed instead. */
  for: string;
  due: TenderDue | "";
  /** One deadline day (ISO date); replaces `due`. */
  day: string;
  value: TenderValueFilter | "";
};
export const noTenderFilters: TenderFilters = {
  q: "",
  cpv: "",
  buyer: "",
  for: "",
  due: "",
  day: "",
  value: "",
};

/** Filters from a query string; malformed values are ignored. */
export function parseTenderFilters(query: string): TenderFilters {
  const params = new URLSearchParams(query);
  const matching = (name: string, pattern: RegExp) => {
    const value = params.get(name) || "";
    return pattern.test(value) ? value : "";
  };
  const due = params.get("due") || "";
  const value = params.get("value") || "";
  return {
    q: (params.get("q") || "").slice(0, 200),
    cpv: matching("cpv", /^[0-9]{2}$/),
    buyer: matching("buyer", /^[0-9]{11}$/),
    for: matching("for", /^[0-9]{11}$/),
    due: due in dueWindows ? (due as TenderDue) : "",
    day: matching("day", /^20[0-9]{2}-[01][0-9]-[0-3][0-9]$/),
    value: value in tenderValueLabels ? (value as TenderValueFilter) : "",
  };
}

export function serializeTenderFilters(filters: TenderFilters) {
  const params = new URLSearchParams();
  if (filters.q.trim()) params.set("q", filters.q.trim());
  if (filters.cpv) params.set("cpv", filters.cpv);
  if (filters.buyer) params.set("buyer", filters.buyer);
  if (filters.for) params.set("for", filters.for);
  if (filters.day) params.set("day", filters.day);
  else if (filters.due) params.set("due", filters.due);
  if (filters.value) params.set("value", filters.value);
  return params.toString();
}
