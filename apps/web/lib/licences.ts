/**
 * Company licences and registrations (PTAC, VID, ZVA, PVD, SPRK): wording of
 * statuses, dates and provenance. The API owns matching (exact registration
 * number) and order; labels for dates come from the source's own column names.
 */
import { date, money, number } from "./format.ts";

export type LicenceStatus =
  | "active"
  | "registered"
  | "approved"
  | "suspended"
  | "inactive"
  | "cancelled"
  | "removed";

/** "number" replaces the stored record number in the heading; "key" is machine-only. */
export type LicenceDetail = {
  label: string;
  value: string | number;
  type: "text" | "date" | "eur" | "number" | "key";
};

export type Licence = {
  id: string;
  family: string;
  kind: "licence" | "registration";
  record_number: string;
  holder_name: string;
  holder_identifier: string | null;
  holder_country: string | null;
  holder_address: string | null;
  premises_address: string | null;
  status: LicenceStatus;
  status_label: string;
  granted_on: string | null;
  valid_until: string | null;
  suspended_on: string | null;
  cancelled_on: string | null;
  restored_on: string | null;
  removed_on: string | null;
  scope: string | null;
  details: LicenceDetail[];
  source: string;
};

export type LicenceSource = {
  key: string;
  register: string;
  family: string;
  kind: "licence" | "registration";
  title: string;
  publisher: string;
  dataset_url: string;
  resource_url: string;
  licence_id: string;
  source_modified_at: string | null;
  acquired_at: string;
  published_at: string;
  row_count: number;
  /** Source column names for each stored field, plus the short family label. */
  labels: Record<string, string | null>;
};

export type LicenceFamily = {
  source: string;
  total: number;
  statuses: { status: LicenceStatus; status_label: string; count: number }[];
};

export type CompanyLicences = {
  available: boolean;
  registration_number: string;
  total: number;
  /** Per source: every stored record counted; `items` holds a page of each. */
  families: LicenceFamily[];
  items: Licence[];
  sources: LicenceSource[];
  notes: string[];
};

export const kindLabel = (kind: Licence["kind"]) =>
  kind === "registration" ? "Reģistrācija" : "Licence";

/** Visual tone only; the published status label is always shown verbatim. */
export function statusTone(status: LicenceStatus) {
  if (status === "active" || status === "registered" || status === "approved")
    return "current";
  if (status === "suspended") return "paused";
  return "ended";
}

/** The date field that belongs to the current status, e.g. granted_on for "active". */
const statusField = {
  active: "granted_on",
  registered: "granted_on",
  approved: null,
  suspended: "suspended_on",
  cancelled: "cancelled_on",
  removed: "removed_on",
  inactive: null,
} as const;

/** The date that belongs to the current status, e.g. "kopš 14.08.2023." ("no" while still ahead). */
export function statusDate(
  item: Licence,
  today = new Date().toISOString().slice(0, 10),
) {
  const field = statusField[item.status];
  const value = field && item[field];
  if (!value) return "";
  if (item.status !== "active" && item.status !== "registered")
    return date(value);
  return value > today ? `no ${date(value)}` : `kopš ${date(value)}`;
}

const dateFields = [
  "granted_on",
  "valid_until",
  "suspended_on",
  "restored_on",
  "cancelled_on",
  "removed_on",
] as const;

const visible = (detail: LicenceDetail) =>
  detail.type !== "key" && detail.type !== "number";

/** The number people know: a stored composite key (licence/premises) shows its licence number. */
export const displayNumber = (item: Licence) =>
  String(
    item.details.find((detail) => detail.type === "number")?.value ??
      item.record_number,
  );

/** [label, value] rows in source wording; empty values are left out. */
export function licenceFacts(item: Licence, source?: LicenceSource) {
  const labels = source?.labels || {};
  const facts: [string, string][] = [];
  // The header already shows the status date; do not repeat it as a fact.
  const shown = statusDate(item) ? statusField[item.status] : null;
  // The premises lead: one holder can have hundreds of them.
  if (item.premises_address)
    facts.push([
      labels.premises_address || "Darbības vieta",
      item.premises_address,
    ]);
  for (const field of dateFields) {
    const value = item[field];
    if (value && field !== shown)
      facts.push([labels[field] || field, date(value)]);
  }
  if (item.scope) facts.push([labels.scope || "Darbības joma", item.scope]);
  for (const detail of item.details.filter(visible))
    facts.push([
      detail.label,
      detail.type === "date"
        ? date(String(detail.value))
        : detail.type === "eur"
          ? money(Number(detail.value))
          : String(detail.value),
    ]);
  // Holder (legal) address and the separate service/actual premises address.
  if (item.holder_address)
    facts.push([
      labels.holder_address || "Juridiskā adrese",
      item.holder_address,
    ]);
  return facts;
}

/** "PTAC dati atjaunināti 09.10.2026., kopija iegūta 09.10.2026." */
export function sourceCaption(source: LicenceSource) {
  const parts = [];
  if (source.source_modified_at)
    parts.push(`avots atjaunināts ${date(source.source_modified_at)}`);
  parts.push(`kopija iegūta ${date(source.acquired_at)}`);
  return parts.join(", ");
}

export const familyLabel = (item: Licence, source?: LicenceSource) =>
  source?.labels.family || source?.title || item.family;

const isCurrent = (status: LicenceStatus) =>
  status === "active" || status === "registered" || status === "approved";

/** "Spēkā 847 · Apturēta 12": a family's records by published status, current first. */
export function familySummary(family: LicenceFamily) {
  return [...family.statuses]
    .sort(
      (a, b) =>
        +isCurrent(b.status) - +isCurrent(a.status) || b.count - a.count,
    )
    .map((s) => `${s.status_label} ${number(s.count)}`)
    .join(" · ");
}
