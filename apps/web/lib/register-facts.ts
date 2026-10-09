/**
 * Official register facts (VID, PTAC, IUB, UR open data) under a company's
 * exact registration number. The API owns matching and order; this module only
 * words the published facts, their dates and provenance.
 */
import { date, money, number, plural } from "./format.ts";

export type FactFamily =
  | "min_wage"
  | "blacklist"
  | "decisions"
  | "commitments"
  | "complaints"
  | "public_benefit"
  | "interest_representatives";

export type RegisterFact = {
  id: string;
  family: FactFamily;
  record_number: string;
  subject_name: string;
  role: "buyer" | "complainant" | null;
  event_on: string | null;
  start_on: string | null;
  end_on: string | null;
  status: string | null;
  status_label: string | null;
  title: string | null;
  amount: number | null;
  currency: string | null;
  url: string | null;
  details: {
    reference?: string;
    description?: string;
    procurement_id?: string;
    type?: string;
    meeting_on?: string;
    decisions?: {
      type?: string | null;
      date?: string | null;
      url?: string | null;
      number?: string | null;
      decided_on?: string | null;
      effective_on?: string | null;
      decision?: string | null;
    }[];
    counterpart_role?: string;
    counterpart_name?: string;
    counterpart_number?: string;
    areas?: { name: string; since: string | null }[];
    updated_on?: string;
  };
  /** False for earlier periods of an accumulating list (VID minimum wage). */
  in_latest: boolean;
  source: string;
};

export type FactSource = {
  key: string;
  register: string;
  family: FactFamily;
  title: string;
  publisher: string;
  dataset_url: string;
  licence_id: string;
  source_modified_at: string | null;
  acquired_at: string;
  published_at: string;
  row_count: number;
  labels: Record<string, unknown>;
};

export type RegisterFactsOverview = {
  available: boolean;
  counts: Partial<Record<FactFamily, number>>;
  items: RegisterFact[];
  sources: FactSource[];
};

export type CompanyRecords = RegisterFactsOverview & {
  registration_number: string;
  notes: string[];
};

export const familyTitles: Record<FactFamily, string> = {
  min_wage: "VID: darbinieku vidējā alga ≤ minimālā",
  blacklist: "PTAC melnais saraksts",
  decisions: "PTAC lēmumi",
  commitments: "PTAC rakstveida apņemšanās",
  complaints: "Sūdzības Iepirkumu uzraudzības birojā",
  public_benefit: "Sabiedriskā labuma organizācijas statuss",
  interest_representatives: "Interešu pārstāvju saraksts",
};

/** Families shown as dated red flags; statuses and complaints are not flags. */
export const flagFamilies: FactFamily[] = [
  "min_wage",
  "blacklist",
  "decisions",
  "commitments",
];

export const factCount = (overview: RegisterFactsOverview | null | undefined) =>
  Object.values(overview?.counts || {}).reduce(
    (sum, count) => sum + (count || 0),
    0,
  );

const lastDay = (iso: string) => {
  const [year, month] = iso.split("-").map(Number);
  return new Date(Date.UTC(year, month, 0)).getUTCDate();
};

/** "07.2026" for a whole calendar month, otherwise "01.07.2026.–15.07.2026.". */
export function factPeriod(start: string | null, end: string | null) {
  if (!start) return "";
  if (
    end &&
    start.slice(0, 7) === end.slice(0, 7) &&
    start.endsWith("-01") &&
    Number(end.slice(8, 10)) === lastDay(end)
  )
    return `${start.slice(5, 7)}.${start.slice(0, 4)}`;
  return end && end !== start ? `${date(start)}–${date(end)}` : date(start);
}

/** The newest VID minimum-wage listing in the latest published list, if any. */
export function currentMinWage(items: readonly RegisterFact[]) {
  return (
    items
      .filter((item) => item.family === "min_wage" && item.in_latest)
      .sort((a, b) => (b.start_on || "").localeCompare(a.start_on || ""))[0] ||
    null
  );
}

export const factDate = (item: RegisterFact) =>
  item.event_on || item.start_on || null;

/** "avots atjaunināts 25.09.2026., kopija iegūta 09.10.2026." */
export function factSourceCaption(source: FactSource) {
  const parts = [];
  if (source.source_modified_at)
    parts.push(`avots atjaunināts ${date(source.source_modified_at)}`);
  parts.push(`kopija iegūta ${date(source.acquired_at)}`);
  return parts.join(", ");
}

export type RegisterHighlight = {
  family: FactFamily;
  text: string;
  period: string;
  explanation: string;
  items: RegisterFact[];
  source: FactSource | null;
};

const explanations: Partial<Record<FactFamily, string>> = {
  min_wage:
    "VID publicē darba devējus, kuru darbinieku vidējais mēneša atalgojums periodā ir valstī noteiktās minimālās mēneša darba algas apmērā vai mazāks. Saraksts neparāda iemeslu, piemēram, nepilnu darba laiku. Salikums neko nepārrēķina.",
  blacklist:
    "PTAC melnajā sarakstā publicē komersantus, kas nav izpildījuši Patērētāju strīdu risināšanas komisijas lēmumus. Lēmuma statuss rādīts, kā to publicē PTAC.",
  decisions:
    "PTAC administratīvie akti patērētāju kolektīvo interešu lietās. Lēmuma statuss (piemēram, “Pārsūdzēts”) un soda nauda rādīti, kā tos publicē PTAC.",
  commitments:
    "Komersanta rakstveida apņemšanās PTAC labprātīgi novērst patērētāju kolektīvo interešu pārkāpumu.",
};

function latest(items: RegisterFact[]) {
  return [...items].sort((a, b) =>
    (factDate(b) || "").localeCompare(factDate(a) || ""),
  );
}

/** One "Svarīgākais" line per red-flag family, in a fixed order. */
export function registerHighlights(
  overview: RegisterFactsOverview | null | undefined,
): RegisterHighlight[] {
  if (!overview?.available) return [];
  const sources = new Map(overview.sources.map((s) => [s.key, s]));
  const result: RegisterHighlight[] = [];
  for (const family of flagFamilies) {
    let items = latest(overview.items.filter((i) => i.family === family));
    if (family === "min_wage") {
      const current = currentMinWage(items);
      items = current ? [current] : [];
    }
    if (!items.length) continue;
    const [newest] = items;
    const count = items.length;
    let text: string;
    if (family === "min_wage")
      text =
        "VID sarakstā: darbinieku vidējā mēneša alga ir minimālās algas apmērā vai mazāka";
    else if (family === "blacklist")
      text =
        count === 1
          ? "PTAC melnajā sarakstā: nav izpildīts Patērētāju strīdu risināšanas komisijas lēmums"
          : `PTAC melnajā sarakstā: nav izpildīti ${number(count)} Patērētāju strīdu risināšanas komisijas lēmumi`;
    else if (family === "decisions") {
      const fines = items
        .map((i) => i.amount)
        .filter((v): v is number => v != null);
      const total = money(fines.reduce((a, b) => a + b, 0));
      text =
        count === 1
          ? `PTAC lēmums: ${(newest.title || "patērētāju tiesības").toLowerCase()}${fines.length ? `; soda nauda ${total}` : ""}`
          : `${number(count)} PTAC ${plural(count, "lēmums", "lēmumi")}${fines.length ? `; soda naudas kopā ${total}` : ""}`;
    } else
      text =
        count === 1
          ? `Rakstveida apņemšanās PTAC${newest.title ? `: ${newest.title.replace(/^Apņemšanās /, "").toLowerCase()}` : ""}`
          : `${number(count)} rakstveida apņemšanās PTAC`;
    result.push({
      family,
      text,
      period:
        family === "min_wage"
          ? factPeriod(newest.start_on, newest.end_on)
          : date(factDate(newest)),
      explanation: explanations[family] || "",
      items,
      source: sources.get(newest.source) || null,
    });
  }
  return result;
}

/** One line per record: date, reference, status, fine — as published. */
export function factLine(item: RegisterFact) {
  const parts: string[] = [];
  if (item.family === "min_wage")
    parts.push(factPeriod(item.start_on, item.end_on));
  else if (factDate(item)) parts.push(date(factDate(item)));
  if (item.details.reference) parts.push(`Nr. ${item.details.reference}`);
  if (item.family === "decisions" && item.title) parts.push(item.title);
  if (item.status_label) parts.push(item.status_label);
  if (item.amount != null)
    parts.push(`soda nauda ${money(item.amount, item.currency || "EUR")}`);
  return parts.filter(Boolean).join(" · ");
}

export const complaintRole = (item: RegisterFact) =>
  item.role === "buyer" ? "Pasūtītājs" : "Sūdzības iesniedzējs";

/** "Spēkā esošs kopš 19.07.2007." or "Atņemts 20.03.2019." */
export function statusLine(item: RegisterFact) {
  if (!item.status_label) return "";
  if (item.status === "active" && item.start_on)
    return `${item.status_label} kopš ${date(item.start_on)}`;
  if (item.end_on) return `${item.status_label} ${date(item.end_on)}`;
  return item.status_label;
}
