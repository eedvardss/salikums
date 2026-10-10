/**
 * Hronoloģija: presentation of the dated register events the API builds.
 * The API owns which records become events and which date each carries; this
 * module only groups them by year and words their published facts.
 */
import { date, money, number, plural } from "./format.ts";

export type ChronologyCategory =
  | "register"
  | "people"
  | "ownership"
  | "capital"
  | "status"
  | "tax"
  | "authority"
  | "support";

export type ChronologyParty = {
  name: string;
  kind: "person" | "entity" | "company";
  registration_number: string | null;
  person_ref: string | null;
  status?: string;
};

type FlowEnd = {
  registration_number: string | null;
  code: string;
  name: string | null;
} | null;

export type ChronologyEvent = {
  id: string;
  type: string;
  category: ChronologyCategory;
  label: string;
  date: string;
  date_kind: string;
  date_label: string;
  other_dates: { kind: string; label: string; date: string }[];
  party: ChronologyParty | null;
  role: string | null;
  detail: string | null;
  flow: { from: FlowEnd; to: FlowEnd } | null;
  shares: number | null;
  votes: number | null;
  amount: number | null;
  currency: string | null;
  source: { table: string; record_id: string };
};

export type ChronologyPage = {
  items: ChronologyEvent[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
  years: { year: number; count: number }[];
  undated_count: number;
  snapshot_at: string;
  sources: { name: string; url: string; observed_at: string }[];
  notes: string[];
};

/** Dot colours stay quiet; the legend names each family. */
export const categoryLabels: Record<ChronologyCategory, string> = {
  register: "Reģistrs",
  people: "Amatpersonas",
  ownership: "Īpašnieki",
  capital: "Kapitāls",
  status: "Statuss un ierobežojumi",
  tax: "VID",
  authority: "Uzraudzība un sūdzības",
  support: "Valsts atbalsts",
};

export const sourceLabels: Record<string, string> = {
  register: "Uzņēmumu reģistrs",
  officers: "Amatpersonas",
  members: "Dalībnieki",
  stockholders: "Akcionāri",
  beneficial_owners: "Patiesie labuma guvēji",
  equity_capitals: "Pamatkapitāls",
  register_name_history: "Nosaukumu vēsture",
  reorganizations: "Reorganizācijas",
  memorandum_date: "Dibināšanas dokumenti",
  liquidations: "Likvidācijas",
  insolvency_legal_person_proceeding: "Maksātnespējas procesi",
  suspensions_prohibitions: "Darbības apturēšana un aizliegumi",
  securing_measures: "Nodrošinājumi",
  sanctions: "Sankciju ieraksti",
  pdb_pvnmaksataji_odata: "VID PVN maksātāji",
  "vid:min_wage": "VID darba devēji ar vidējo algu ≤ minimālā",
  "vid:public_benefit": "VID sabiedriskā labuma organizācijas",
  "ptac:blacklist": "PTAC melnais saraksts",
  "ptac:decisions": "PTAC lēmumi",
  "ptac:commitments": "PTAC rakstveida apņemšanās",
  "iub:complaints": "IUB sūdzības",
  "ur:interest_representatives": "UR interešu pārstāvju saraksts",
  "fm:deminimis": "De minimis atbalsta reģistrs (FM)",
};

/** Consecutive same-year runs of an already newest-first list. */
export function groupByYear(items: readonly ChronologyEvent[]) {
  const groups: { year: number; items: ChronologyEvent[] }[] = [];
  for (const item of items) {
    const year = Number(item.date.slice(0, 4));
    const last = groups.at(-1);
    if (last && last.year === year) last.items.push(item);
    else groups.push({ year, items: [item] });
  }
  return groups;
}

export type TimelineRow =
  | { kind: "event"; event: ChronologyEvent }
  | {
      kind: "bundle";
      key: string;
      date: string;
      type: string;
      events: ChronologyEvent[];
    };

/** Runs at least this long collapse into one row (e.g. hundreds of shareholders). */
export const bundleThreshold = 4;

/**
 * Consecutive events of one type on one date become one expandable row, so a
 * mass registration does not bury the rest of the history. Order is kept.
 */
export function timelineRows(items: readonly ChronologyEvent[]) {
  const runs: ChronologyEvent[][] = [];
  for (const item of items) {
    const last = runs.at(-1);
    if (last && last[0].date === item.date && last[0].type === item.type)
      last.push(item);
    else runs.push([item]);
  }
  return runs.flatMap((run): TimelineRow[] =>
    run.length >= bundleThreshold
      ? [
          {
            kind: "bundle",
            key: `${run[0].date}:${run[0].type}`,
            date: run[0].date,
            type: run[0].type,
            events: run,
          },
        ]
      : run.map((event) => ({ kind: "event", event })),
  );
}

const bundleLabels: Record<string, string> = {
  officer: "Amatpersonas",
  member: "Dalībnieki",
  stockholder: "Akcionāri",
  beneficial_owner: "Patiesie labuma guvēji",
  securing_measure: "Nodrošinājuma līdzekļi",
};

/** "Akcionāri: 914 ieraksti" for a collapsed run. */
export function bundleTitle(events: readonly ChronologyEvent[]) {
  const label = bundleLabels[events[0].type] || events[0].label;
  return `${label}: ${number(events.length)} ${plural(events.length, "ieraksts", "ieraksti")}`;
}

/** The date kind shared by a run, or null when its records differ. */
export function sharedDateLabel(events: readonly ChronologyEvent[]) {
  const labels = new Set(events.map((e) => e.date_label));
  return labels.size === 1 ? events[0].date_label : null;
}

/** "30.05." for an ISO day: the year is already the group heading. */
export const shortDay = (day: string) =>
  `${day.slice(8, 10)}.${day.slice(5, 7)}.`;

/** The register's placeholder for a holder it publishes without a name. */
export const unnamedParty = "Nosaukums nav norādīts";

const unit = (type: string, count: number) =>
  type === "stockholder"
    ? plural(count, "akcija", "akcijas")
    : plural(count, "daļa", "daļas");

/** Text after the label: the published subject of the event, if any. */
export function eventSubject(event: ChronologyEvent) {
  if (event.type === "name_change") return event.detail;
  if (event.type === "capital")
    return [
      event.detail,
      event.amount != null ? money(event.amount, event.currency || "") : null,
    ]
      .filter(Boolean)
      .join(" ");
  if (event.type === "reorganization") return event.detail;
  return null;
}

/** Secondary facts as published: holdings, process details, other dates. */
export function eventFacts(event: ChronologyEvent) {
  const facts: string[] = [];
  if (event.type === "member" || event.type === "stockholder") {
    // A published zero means the register gives no figure, not a holding of nothing.
    if (event.shares)
      facts.push(
        `${number(event.shares, 4)} ${unit(event.type, event.shares)}`,
      );
    if (event.votes)
      facts.push(
        `${number(event.votes)} ${plural(event.votes, "balss", "balsis")}`,
      );
    if (event.amount != null && event.currency)
      facts.push(`nominālvērtība ${money(event.amount, event.currency)}`);
  } else if (
    !["name_change", "capital", "reorganization"].includes(event.type) &&
    event.detail &&
    !event.type.startsWith("vat_")
  ) {
    facts.push(event.detail);
  }
  if (event.type.startsWith("insolvency") && event.role)
    facts.unshift(event.role);
  if (event.type === "securing_measure" && event.role) facts.push(event.role);
  if (event.type === "state_aid" && event.amount != null)
    facts.push(money(event.amount, event.currency || "EUR"));
  if (event.type === "ptac_decision" && event.amount != null)
    facts.push(`soda nauda ${money(event.amount, event.currency || "EUR")}`);
  for (const other of event.other_dates)
    facts.push(`${other.label.toLowerCase()} ${date(other.date)}`);
  return facts;
}

/** Role text shown after a role holder's name. */
export function eventRole(event: ChronologyEvent) {
  return event.party ? event.role : null;
}

/** Link for a party: a company page, or the existing person source anchor. */
export function partyHref(party: ChronologyParty | null) {
  if (!party) return null;
  if (party.registration_number && /^\d{11}$/.test(party.registration_number))
    return `/company/${party.registration_number}`;
  if (party.person_ref)
    return `/person/${encodeURIComponent(party.person_ref)}`;
  return null;
}
