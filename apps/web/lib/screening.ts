/**
 * Batch screening (/screening): turning pasted text or a small file into one
 * entry per company, and presenting the API's explicit resolution states.
 * The server owns matching; this module never guesses a company.
 */
import { date, money, number, plural } from "./format.ts";
import type {
  MatchLevel,
  MatchStrength,
  SanctionsCounts,
  SanctionsSource,
} from "./sanctions.ts";

/** Companies per check; the API refuses more with a 422. */
export const screeningLimit = 50;
/** Uploaded files are read in the browser; larger files are refused. */
export const screeningFileLimit = 1024 * 1024;

export type ScreeningCandidate = {
  registration_number: string;
  name: string;
  legal_name: string | null;
  legal_form: string | null;
  status: string;
  address: string | null;
  registered_on: string | null;
};
export type RegisterRecord = {
  kind: string;
  label: string;
  count: number;
  latest_on: string | null;
  ended_on: string | null;
  /** True: the source records no end; false: ended; null: the source has no end field. */
  open: boolean | null;
};
/** VID minimum-wage list and PTAC records, summarised per family. */
export type OfficialRecord = {
  family: string;
  label: string;
  count: number;
  latest_on: string | null;
  period_end: string | null;
  fines_eur: number | null;
  source: string;
};
/** De minimis aid in the Finance Ministry register (last three fiscal years). */
export type StateAidSummary = {
  records: number;
  amount_eur: number;
  latest_on: string | null;
  institutions: string[];
};
export type SanctionRecord = {
  list: string | null;
  program: string | null;
  entry_date: string | null;
  position: string | null;
  subject_name: string | null;
  registered_on: string | null;
};
export type ScreeningCompany = {
  registration_number: string;
  name: string;
  legal_name: string;
  legal_form: string | null;
  status: string;
  registered_on: string | null;
  terminated_on: string | null;
  address: string | null;
  municipality: string | null;
  industry: string | null;
  industry_year: string | null;
  financial: {
    year: number;
    report_id: string;
    period_start: string | null;
    period_end: string | null;
    turnover: number | null;
    profit_after_tax: number | null;
    employees: number | null;
    equity: number | null;
  } | null;
  latest_report_year: number | null;
  vat: {
    active: boolean;
    registered_on: string | null;
    excluded_on: string | null;
  } | null;
  tax_rating: {
    value: string | null;
    description: string | null;
    date: string | null;
  } | null;
  register_records: RegisterRecord[];
  official_records?: OfficialRecord[];
  state_aid?: StateAidSummary | null;
  sanctions: SanctionRecord[];
  /** Official sanctions lists; null when they are not imported. */
  sanctions_lists?: {
    counts: SanctionsCounts;
    matches: ListMatch[];
  } | null;
};
export type ListMatch = {
  level: MatchLevel;
  strength: MatchStrength;
  role: string;
  subject_name: string;
  entry_name: string;
  source: string;
  regimes: string[];
  url: string | null;
};
export type Resolution =
  | "registration_number"
  | "name"
  | "choice"
  | "ambiguous"
  | "not_found"
  | "invalid";
export type ScreeningItem = {
  line: number;
  input: string;
  occurrences: number;
  resolution: Resolution;
  reason: string | null;
  candidates: ScreeningCandidate[];
  candidate_total: number;
  form_mismatch: boolean;
  /** The only exact match is inactive while active companies carry a similar name. */
  inactive_exact?: boolean;
  company: ScreeningCompany | null;
  same_as_line: number | null;
};
export type ScreeningSource = {
  name: string;
  url: string;
  observed_at: string;
};
export type ScreeningResult = {
  year: number | null;
  snapshot_at: string;
  limit: number;
  checks: Record<string, boolean>;
  sources: Record<string, ScreeningSource>;
  /** The sanctions lists and versions every company was checked against. */
  sanctions_lists?: SanctionsSource[];
  /** The de minimis register export the aid columns come from; null: not imported. */
  state_aid_source?: {
    title: string;
    publisher: string;
    dataset_url: string;
    licence_id: string;
    source_modified_at: string | null;
    acquired_at: string;
    window_start: string | null;
    latest_assigned_on: string | null;
  } | null;
  counts: Record<string, number>;
  items: ScreeningItem[];
};

// Same literal separator list as the API's name keys.
const separators = /[ \t\n\r "'`´‘’‚().,;:!?/\\|&+*_–—„“”«»-]+/g;
const compactNumber = /^(?:LV)?(\d+)$/i;
const registration = /^(?:LV)?(\d{9}|\d{11})$/i;
// Written legal forms that follow a comma ("Paraugenergo, AS") belong to the name.
const formSuffix =
  /^(?:sia|as|ik|zs|ks|ps|vas|vsia|psia|kb|ltd|llc|oü|ou|uab|gmbh|ab|oy)$/i;
const headerWords =
  /^(?:nr\.?|#|name|nosaukums|uzņēmums|uznemums|company|reģ(?:istrācijas)?\.?\s*(?:nr|numurs)\.?|registration(?:[ _]number)?|regcode|reg(?:\.|[ _]?no)?)$/i;

/** Registration-number shape of one cell (spaces, dots, dashes and an LV prefix allowed). */
export function registrationNumber(cell: string): string | null {
  const match = registration.exec(cell.replace(/[\s.\-]/g, ""));
  return match ? match[1] : null;
}

/** Fields of one line split on `delimiter`, honouring CSV double quotes at a field start. */
function fields(line: string, delimiter: string): string[] {
  const cells: string[] = [];
  let cell = "";
  let index = 0;
  while (index <= line.length) {
    if (line[index] === '"' && cell.trim() === "") {
      cell = "";
      index += 1;
      while (index < line.length) {
        if (line[index] === '"' && line[index + 1] === '"') {
          cell += '"';
          index += 2;
        } else if (line[index] === '"') {
          index += 1;
          break;
        } else cell += line[index++];
      }
    }
    if (index >= line.length || line[index] === delimiter) {
      cells.push(cell.trim());
      cell = "";
      index += 1;
    } else cell += line[index++];
  }
  return cells;
}

/** Cells of one pasted line: tab or semicolon (spreadsheet/CSV), otherwise commas. */
export function splitCells(line: string): string[] {
  const delimiter = line.includes("\t") ? "\t" : line.includes(";") ? ";" : ",";
  let cells = fields(line, delimiter);
  if (delimiter === ",")
    cells = cells.reduce<string[]>((joined, cell) => {
      if (joined.length && formSuffix.test(cell))
        joined[joined.length - 1] += `, ${cell}`;
      else joined.push(cell);
      return joined;
    }, []);
  return cells.filter(Boolean);
}

/**
 * One entry per company. A row holding registration numbers uses only those
 * (a spreadsheet row "Name ⇥ 40003900008" is one company); otherwise each cell
 * is a separate name. A file's header row is dropped.
 */
export function parseEntries(text: string, file = false): string[] {
  const rows = text
    .replace(/^﻿/, "")
    .split(/\r\n|\r|\n/)
    .map(splitCells)
    .filter((cells) => cells.length);
  const numbered = rows.map((cells) => cells.filter(registrationNumber));
  const header =
    file &&
    rows.length > 1 &&
    !numbered[0].length &&
    (numbered.slice(1).some((cells) => cells.length) ||
      rows[0].every((cell) => headerWords.test(cell)));
  return rows.flatMap((cells, index) =>
    header && index === 0
      ? []
      : numbered[index].length
        ? numbered[index]
        : cells,
  );
}

/** Client-side de-duplication key; the API merges at least these entries. */
export function entryKey(entry: string) {
  const compact = compactNumber.exec(entry.replace(/[\s.\-]/g, ""));
  if (compact) return `n:${compact[1]}`;
  const folded = entry
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(separators, " ")
    .trim();
  return `q:${folded}`;
}

/** Entries in the user's order without repeats. */
export function uniqueEntries(entries: string[]) {
  const seen = new Set<string>();
  return entries.filter((entry) => {
    const key = entryKey(entry);
    return !seen.has(key) && seen.add(key);
  });
}

/** Short inputs live in the URL (shareable, reload-safe); long lists stay in memory. */
export function urlEntries(entries: string[]) {
  const value = entries.join("\n");
  return entries.length && entries.length <= 10 && value.length <= 300
    ? value
    : null;
}

export const companiesLabel = (count: number) =>
  `${number(count)} ${plural(count, "uzņēmums", "uzņēmumi")}`;

/** "12 / 50" plus why the list cannot be checked, or "" when it can. */
export function entryBlock(count: number) {
  if (!count) return "Ievadi vismaz vienu reģistrācijas numuru vai nosaukumu.";
  if (count > screeningLimit)
    return `Vienā pārbaudē var būt līdz ${screeningLimit} uzņēmumiem; sarakstā ir ${number(count)}. Sadali to vairākās daļās.`;
  return "";
}

export const resolutionLabels: Record<Resolution, string> = {
  registration_number: "Pēc reģistrācijas numura",
  name: "Precīzs nosaukums",
  choice: "Tava izvēle",
  ambiguous: "Jāizvēlas uzņēmums",
  not_found: "Nav atrasts",
  invalid: "Nederīga ievade",
};

export function invalidReason(reason: string | null) {
  return reason === "registration_number"
    ? "Reģistrācijas numurā jābūt 11 cipariem (vecākiem ierakstiem — 9)."
    : reason === "short_name"
      ? "Nosaukums ir pārāk īss precīzai meklēšanai. Ievadi pilnāku nosaukumu vai reģistrācijas numuru."
      : reason === "too_long"
        ? "Ievade ir garāka par 200 rakstzīmēm."
        : "Ievadi reģistrācijas numuru vai nosaukumu.";
}

/** Which earlier line already shows the same company (after the user's choices). */
export function withRepeats(items: ScreeningItem[]) {
  const first = new Map<string, number>();
  return items.map((item) => {
    const id = item.company?.registration_number;
    if (!id) return { ...item, same_as_line: null };
    const earlier = first.get(id);
    if (earlier === undefined) first.set(id, item.line);
    return { ...item, same_as_line: earlier ?? null };
  });
}

export function screeningCounts(items: ScreeningItem[]) {
  const counts = { resolved: 0, ambiguous: 0, not_found: 0, invalid: 0 };
  for (const item of items) {
    if (item.company) counts.resolved += 1;
    else if (item.resolution in counts)
      counts[item.resolution as keyof typeof counts] += 1;
  }
  return counts;
}

/** "Atrasti 30 · jāizvēlas 2 · nav atrasti 1 · nederīgi 1" — only non-zero parts. */
export function countsSummary(counts: ReturnType<typeof screeningCounts>) {
  return [
    [counts.resolved, "atrasts", "atrasti"],
    [counts.ambiguous, "jāizvēlas", "jāizvēlas"],
    [counts.not_found, "nav atrasts", "nav atrasti"],
    [counts.invalid, "nederīgs", "nederīgi"],
  ]
    .filter(([count]) => count)
    .map(
      ([count, one, other]) =>
        `${number(count as number)} ${plural(count as number, one as string, other as string)}`,
    )
    .join(" · ");
}

/** "2× · pēdējais 02.05.2024. · beigu datums nav norādīts" — after the record's label. */
export function recordDetails(record: RegisterRecord) {
  return [
    record.count > 1 ? `${record.count}×` : "",
    record.latest_on ? `pēdējais ${date(record.latest_on)}` : "",
    record.open
      ? "beigu datums nav norādīts"
      : record.open === false && record.ended_on
        ? `beidzās ${date(record.ended_on)}`
        : "",
  ]
    .filter(Boolean)
    .join(" · ");
}

export const stateAidDetails = (aid: StateAidSummary) =>
  [
    aid.records > 1 ? `${aid.records}×` : "",
    aid.latest_on ? `pēdējais ${date(aid.latest_on)}` : "",
    aid.institutions.join(", "),
  ]
    .filter(Boolean)
    .join(" · ");

export function officialDetails(record: OfficialRecord) {
  if (record.family === "min_wage")
    return record.latest_on
      ? `${date(record.latest_on)}–${date(record.period_end)}`
      : "";
  return [
    record.count > 1 ? `${record.count}×` : "",
    record.latest_on ? `pēdējais ${date(record.latest_on)}` : "",
    record.fines_eur != null
      ? `soda ${record.count > 1 ? "naudas kopā" : "nauda"} ${money(record.fines_eur)}`
      : "",
  ]
    .filter(Boolean)
    .join(" · ");
}

/** "Patiesais labuma guvējs Pēteris Testovs: Petr TESTOV"; the company itself is not repeated. */
export const listMatchLine = (match: ListMatch) =>
  match.role === "Uzņēmums"
    ? match.entry_name
    : `${match.role} ${match.subject_name}: ${match.entry_name}`;

export function sanctionDetails(record: SanctionRecord) {
  return [
    record.list,
    record.program,
    record.position,
    record.subject_name,
    record.entry_date ? `iekļauts ${date(record.entry_date)}` : "",
  ]
    .filter(Boolean)
    .join(" · ");
}

/** The two companies the compare page shows, when exactly two are chosen. */
export function compareTargets(selected: string[]) {
  return selected.length === 2 && selected.every((id) => /^\d{11}$/.test(id))
    ? (selected as [string, string])
    : null;
}
