/**
 * Sanctions-list screening (EU, UN, OFAC, UK, FID, UR): wording of match
 * strength, list versions and entry facts. The API owns matching and decides
 * which name matches have enough corroboration to be shown at all.
 */
import { date, number, plural } from "./format.ts";

export type SanctionsSource = {
  key: string;
  title: string;
  short_title: string;
  publisher: string;
  url: string;
  licence: string;
  licence_url: string;
  version: string | null;
  published_at: string | null;
  acquired_at: string;
  entries: number;
};

export type SanctionsEntry = {
  id: string;
  source: string;
  entry_id: string;
  subject_type: "person" | "entity" | "vessel" | "aircraft";
  name: string;
  aliases: string[];
  alias_count: number;
  regimes: string[];
  legal_reference: string | null;
  listed_on: string | null;
  url: string | null;
  birth_dates: string[];
  nationalities: string[];
  identifiers: {
    type: string | null;
    number: string;
    country: string | null;
  }[];
  details: Record<string, string | string[] | null>;
};

export type MatchStrength =
  "identifier" | "register_link" | "full_name" | "partial_name";
export type MatchLevel = "confirmed" | "strong" | "medium" | "weak";
export type MatchEvidence =
  | "birth_date_matches"
  | "birth_month_matches"
  | "birth_year_matches"
  | "latvian_entry"
  | null;

export type SanctionsMatch = {
  subject: {
    role: string;
    role_label: string;
    type: "person" | "entity";
    name: string;
    registration_number: string | null;
  };
  strength: MatchStrength;
  level: MatchLevel;
  evidence: MatchEvidence;
  matched_name: string | null;
  entry: SanctionsEntry;
};

export type SanctionsCounts = {
  identifier: number;
  register_link: number;
  name: number;
  hidden: number;
};

export type CompanySanctions = {
  available: boolean;
  registration_number: string;
  checked: SanctionsSource[];
  matches: SanctionsMatch[];
  counts: SanctionsCounts;
  notes: string[];
};

export type PersonSanctions = {
  available: boolean;
  reference: string;
  checked: SanctionsSource[];
  items: Pick<SanctionsMatch, "strength" | "level" | "entry">[];
  notes: string[];
};

/** The list's own publication date, else the date of our copy. */
export const listDate = (source: SanctionsSource) =>
  date(source.published_at || source.acquired_at);

/** "ES 22.09.2026., ANO 08.10.2026., …" */
export const checkedLists = (sources: SanctionsSource[]) =>
  sources.map((s) => `${s.short_title} ${listDate(s)}`).join(", ");

export const confirmed = (match: { strength: MatchStrength }) =>
  match.strength === "identifier" || match.strength === "register_link";

export function matchLabel(match: { strength: MatchStrength }) {
  if (match.strength === "identifier") return "Atbilst identifikators";
  if (match.strength === "register_link") return "UR sasaiste";
  return "Iespējama vārda sakritība";
}

/** What supports the match, in words; never a verdict. */
export function strengthText(
  match: Pick<SanctionsMatch, "strength" | "level" | "evidence" | "entry">,
) {
  if (match.strength === "identifier")
    return "Sarakstā norādīts šis Latvijas reģistrācijas numurs.";
  if (match.strength === "register_link")
    return "Uzņēmumu reģistrs šo ierakstu saistījis ar uzņēmumu.";
  const level =
    match.level === "strong"
      ? "Stipra"
      : match.level === "medium"
        ? "Vidēja"
        : "Vāja";
  const reason =
    match.evidence === "birth_date_matches"
      ? match.strength === "partial_name"
        ? "vārds, uzvārds un dzimšanas datums sakrīt; tēvvārds reģistrā nav norādīts"
        : "vārds un dzimšanas datums sakrīt"
      : match.evidence === "birth_month_matches"
        ? "vārds un dzimšanas mēnesis sakrīt"
        : match.evidence === "birth_year_matches"
          ? "vārds un dzimšanas gads sakrīt"
          : match.evidence === "latvian_entry"
            ? "nosaukums sakrīt, ierakstā norādīta saistība ar Latviju"
            : "sakrīt pilns nosaukums ar juridisko formu";
  return `${level} sakritība: ${reason}. Identitāte nav apstiprināta.`;
}

const internalId = (entry: SanctionsEntry) =>
  entry.source === "lv_fid" || entry.source === "lv_ur";

/** One published detail of an entry as text ("" when absent). */
export function detail(entry: SanctionsEntry, key: string) {
  const value = entry.details[key];
  return Array.isArray(value) ? value.join(", ") : value || "";
}

/** [label, value] rows for one list entry; empty values are left out. */
export function entryFacts(entry: SanctionsEntry, source?: SanctionsSource) {
  const lv = entry.identifiers
    .map((i) => i.number)
    .filter((n) => /^[459]\d{10}$/.test(n.replace(/\D/g, "")));
  const facts: [string, string][] = [
    [
      "Saraksts",
      source ? `${source.title} (${listDate(source)})` : entry.source,
    ],
    ["Ieraksta nr.", internalId(entry) ? "" : entry.entry_id],
    ["Programma", entry.regimes.join(", ")],
    [
      "Tiesiskais pamats",
      entry.legal_reference === entry.regimes.join(", ")
        ? ""
        : entry.legal_reference || "",
    ],
    ["Iekļauts sarakstā", entry.listed_on ? date(entry.listed_on) : ""],
    ["Reģistrācijas nr.", lv.join(", ")],
    [
      "Dzimšanas datums",
      entry.birth_dates
        .map((b) => (/^\d{4}-\d{2}-\d{2}$/.test(b) ? date(b) : b))
        .join(", "),
    ],
    [
      "Pilsonība",
      entry.subject_type === "person" ? entry.nationalities.join(", ") : "",
    ],
    [
      "Citi vārdi",
      entry.aliases.length
        ? entry.aliases.join("; ") +
          (entry.alias_count > entry.aliases.length
            ? ` un vēl ${number(entry.alias_count - entry.aliases.length)}`
            : "")
        : "",
    ],
  ];
  if (entry.source === "lv_fid")
    facts.push(
      ["Iesaldētie līdzekļi", detail(entry, "assets")],
      ["Iesaldēšanas pamatojums", detail(entry, "basis")],
      ["Sarakstā iekļautā persona", detail(entry, "listed_name")],
      ["FID pārbaude", detail(entry, "checked")],
    );
  if (entry.source === "lv_ur")
    facts.push(
      ["Sankciju saraksts", detail(entry, "list")],
      ["Loma uzņēmumā", detail(entry, "position")],
      ["Uzņēmums", detail(entry, "related_name")],
    );
  return facts.filter(([, value]) => value);
}

/** "Vēl 3 vārda sakritības nav rādītas …" or "". */
export function hiddenNote(hidden: number) {
  if (!hidden) return "";
  return `${number(hidden)} ${plural(hidden, "vārda sakritība netiek rādīta", "vārda sakritības netiek rādītas")}: nav apstiprinoša pierādījuma (piemēram, atšķiras dzimšanas datums vai valsts).`;
}

/** Short text for list match counts (print report and signals). */
export function listCounts(counts: SanctionsCounts) {
  const parts = [];
  if (counts.identifier)
    parts.push(
      `${number(counts.identifier)} ${plural(counts.identifier, "identifikators", "identifikatori")}`,
    );
  if (counts.register_link)
    parts.push(
      `${number(counts.register_link)} ${plural(counts.register_link, "UR sasaiste", "UR sasaistes")}`,
    );
  if (counts.name)
    parts.push(
      `${number(counts.name)} ${plural(counts.name, "iespējama vārda sakritība", "iespējamas vārda sakritības")}`,
    );
  return parts.join(" · ") || "Atbilstību nav";
}
