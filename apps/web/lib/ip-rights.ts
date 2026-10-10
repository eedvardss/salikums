/**
 * Company trademarks and designs (Latvian Patent Office open data): wording of
 * marks, validity and classes. The API owns matching (exact name and legal form)
 * and the order, active rights first.
 */
import { date, plural } from "./format.ts";

export type IpGroup = "active" | "pending" | "ended";
export type IpKind = "trademark" | "design";

export type IpClass = { number: number | string; label: string | null };

export type IpRight = {
  id: string;
  kind: IpKind;
  source: string;
  application_number: string;
  registration_number: string | null;
  title: string | null;
  mark_type: string | null;
  mark_type_label: string | null;
  status: string;
  status_label: string;
  status_group: IpGroup;
  applied_on: string | null;
  registered_on: string | null;
  published_on: string | null;
  expires_on: string | null;
  ended_on: string | null;
  classes: IpClass[];
  owner: {
    name: string;
    match_method: "name" | "former_name" | null;
    match_label: string | null;
  };
};

export type IpSource = {
  key: string;
  kind: IpKind;
  title: string;
  publisher: string;
  dataset_url: string;
  licence_id: string;
  source_modified_at: string | null;
  acquired_at: string;
  row_count: number;
};

export type IpCounts = Record<IpKind, Record<IpGroup | "total", number>>;

export type CompanyIpRights = {
  available: boolean;
  registration_number: string;
  counts: IpCounts;
  total: number;
  limit: number;
  offset: number;
  items: IpRight[];
  sources: IpSource[];
  notes: string[];
};

export const groupLabel: Record<IpGroup, string> = {
  active: "Spēkā",
  pending: "Izskatīšanā",
  ended: "Beigušās",
};

/** Active, pending and ended counts over both kinds. */
export function groupCounts(counts: IpCounts) {
  const sum = (group: IpGroup | "total") =>
    (counts.trademark?.[group] || 0) + (counts.design?.[group] || 0);
  return {
    active: sum("active"),
    pending: sum("pending"),
    ended: sum("ended"),
    total: sum("total"),
  };
}

/** The mark's own text; marks without words are named by their type. */
export function rightTitle(item: IpRight) {
  if (item.title) return item.title;
  if (item.kind === "design") return "Dizainparaugs";
  return item.mark_type_label ? `${item.mark_type_label} zīme` : "Preču zīme";
}

/** Number plus short Latvian name; Locarno design classes keep their code only. */
export function classLabel(item: IpClass) {
  return item.label ? `${item.number} · ${item.label}` : `${item.number}`;
}

/** First classes with names, the rest counted: ["32 · Alus…", "33 · …"], "+3". */
export function classSummary(classes: IpClass[], shown = 3) {
  return {
    shown: classes.slice(0, shown).map(classLabel),
    more: classes.slice(shown).map(classLabel),
  };
}

/** Key dates in register wording: "reģistrēta 20.10.2023. · spēkā līdz 30.08.2033.". */
export function rightDates(item: IpRight) {
  const parts: string[] = [];
  if (item.registered_on) parts.push(`reģistrēta ${date(item.registered_on)}`);
  else if (item.applied_on) parts.push(`pieteikta ${date(item.applied_on)}`);
  if (item.ended_on) parts.push(`beigusies ${date(item.ended_on)}`);
  else if (item.expires_on && item.status_group === "active")
    parts.push(`spēkā līdz ${date(item.expires_on)}`);
  return parts.join(" · ");
}

/** "Vārdiska · M 79 085" or the application number while unregistered. */
export function rightNumber(item: IpRight) {
  const kind =
    item.kind === "design" ? "Dizainparaugs" : item.mark_type_label || "";
  const number = item.registration_number
    ? item.registration_number
    : `pieteikums ${item.application_number}`;
  return [kind, number].filter(Boolean).join(" · ");
}

/** Header counts: "123 spēkā · 4 izskatīšanā · 220 beigušās". */
export function countsSummary(counts: IpCounts) {
  const { active, pending, ended } = groupCounts(counts);
  return [
    active && `${active} spēkā`,
    pending && `${pending} izskatīšanā`,
    ended && `${ended} beigušās`,
  ]
    .filter(Boolean)
    .join(" · ");
}

export const rightsNoun = (count: number) =>
  plural(count, "ieraksts", "ieraksti");
