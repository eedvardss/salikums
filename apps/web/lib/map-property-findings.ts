/**
 * One "Svarīgākais" list for a clicked parcel or building. It merges four things that used to be
 * shown separately: the registered cadastral encumbrances, the TAPIS planning restrictions,
 * the special-rule territories and the risk rows (noise, floods, heritage, pollution…).
 *
 * No network access and no thresholds live here: signals keep the rules of
 * `map-property-risks` (server) and `place-analysis` (point checks); this module only
 * deduplicates, explains in plain words, and sorts. Checks without findings collapse
 * into one quiet summary that still tells "nav konstatēts" from "nav datu".
 */
import {
  explainEncumbrance,
  explainPlanning,
  explainZone,
  capitalise,
  type Severity,
} from "./encumbrance-explanations.ts";
import { plural } from "./format.ts";
import { formatDate } from "./map-format.ts";
import type { PropertyRisks, RiskPart, RiskRow } from "./map-property-risks.ts";
import type { Check, CheckItem } from "./place-signals.ts";

export type FindingFact = { label: string; value: string };
export type FindingSource = {
  name: string;
  url?: string | null;
  licence?: string | null;
  date?: string | null;
};
export type Finding = {
  id: string;
  /** One plain sentence: what it means for the owner. */
  title: string;
  /** 2 = a real restriction (icon), 1 = worth knowing, 0 = informative. */
  severity: Severity;
  /** Official classifier codes behind this item. */
  codes: string[];
  /** The full official names, unchanged. */
  official: string[];
  areaM2: number | null;
  basis?: string;
  facts: FindingFact[];
  link?: { href: string; label: string };
  sources: FindingSource[];
  /** Merged items list their members here. */
  parts: Finding[];
  rank: number;
};
export type QuietEntry = {
  id: string;
  label: string;
  state: "clear" | "nodata" | "unavailable";
  detail: { label: string; value: string; state: string; date?: string }[];
  note?: string | null;
};
export type Findings = {
  items: Finding[];
  /** Checked, nothing found. */
  clear: QuietEntry[];
  /** The source does not cover this place. */
  nodata: QuietEntry[];
  /** The source could not be read just now. */
  unavailable: QuietEntry[];
  /** Technical cadastral marks that restrict nothing by themselves. */
  technical: Finding[];
  sources: FindingSource[];
};

export type EncumbranceInput = {
  code: string;
  name: string;
  date: string;
  area: number | null;
  unit: string;
  number: string;
};
export type FindingsInput = {
  encumbrances?: EncumbranceInput[] | null;
  encumbranceSource?: FindingSource;
  risks?: PropertyRisks | null;
  /** Point checks of `place-analysis`; only the planning ones are read here. */
  checks?: Check[] | null;
  marks?: { scope: string; label: string; date: string }[];
  flags?: { unauthorised?: boolean; notForLandBook?: boolean };
};

type Tagged = Finding & { merge?: string; topic?: string };

const VZD =
  "https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atvertie-dati";
export const CADASTRE_SOURCE: FindingSource = {
  name: "VZD · kadastra apgrūtinājumi",
  url: VZD,
  licence: "CC BY 4.0",
};

const money = (value: number) =>
  new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 }).format(value);
/** Lower-cases a label's first letter for mid-sentence use; acronyms (UNESCO, TIN) stay. */
export const lowerFirst = (text: string) =>
  /^\p{Lu}{2,}\b/u.test(text)
    ? text
    : text.charAt(0).toLocaleLowerCase("lv") + text.slice(1);

/** Area in m², as given in the encumbrance register (ha or m²). */
export function encumbranceAreaM2(item: {
  area: number | null;
  unit: string;
}): number | null {
  if (item.area === null || !item.unit) return null;
  if (item.unit === "ha") return item.area * 10_000;
  return item.unit === "m2" || item.unit === "m²" ? item.area : null;
}

/** How prominent a finding is among equals: lower comes first. */
function rankOf(code: string): number {
  if (/^7314|^73130[1-8]|^7313(10|11|14)/.test(code)) return 1;
  if (/^7311/.test(code)) return 3;
  if (/^7313/.test(code)) return 2;
  if (
    /^731202|^731209|^7312060300|^7312030601|^7316030|^731612|^731606|^73160[89]/.test(
      code,
    )
  )
    return 4;
  if (/^7312070/.test(code)) return 8;
  if (/^731[26]/.test(code)) return 9;
  if (/^7315/.test(code)) return 11;
  return 10;
}

const MERGED: Record<
  string,
  { title: (parts: Finding[]) => string; basis?: string; rank: number }
> = {
  utilities: {
    title: (parts) =>
      `Inženiertīklu aizsargjoslas${utilityKinds(parts)} — zemes darbi un būvniecība joslās jāsaskaņo ar tīklu turētājiem.`,
    basis: "Aizsargjoslu likums, 12. un 35. pants",
    rank: 9,
  },
  roads: {
    title: () =>
      "Ielu, ceļu vai dzelzceļa aizsargjoslas — būvniecība un zemes darbi joslā jāsaskaņo ar turētāju.",
    basis: "Aizsargjoslu likums, 13. un 42. pants",
    rank: 10,
  },
  monuments: {
    title: () =>
      "Kultūras pieminekļi — darbiem tajos vajag saskaņojumu ar Nacionālo kultūras mantojuma pārvaldi.",
    basis: "Likums “Par kultūras pieminekļu aizsardzību”",
    rank: 1,
  },
  tin: {
    title: () =>
      "Teritorijas ar īpašiem noteikumiem (TIN) — plānojumā noteikti papildu nosacījumi; skati katru zemāk.",
    basis: "Teritorijas attīstības plānošanas likums",
    rank: 7,
  },
  servitudes: {
    title: () =>
      "Servitūti — citām personām ir tiesības uz noteiktām šīs zemes daļām.",
    basis: "Civillikums, 1130. pants",
    rank: 11,
  },
};

const UTILITY_WORDS: [RegExp, string][] = [
  [/^731205/, "elektrība"],
  [/^73120[18]|^731208/, "gāze"],
  [/^731204/, "sakari"],
  [/^73120101/, "ūdens"],
  [/^731201(02|03)/, "kanalizācija"],
  [/^731201(04|10)/, "meliorācija"],
  [/^731206/, "siltums"],
];
function utilityKinds(parts: Finding[]) {
  const words: string[] = [];
  for (const code of parts.flatMap((part) => part.codes))
    for (const [pattern, word] of UTILITY_WORDS)
      if (pattern.test(code)) {
        if (!words.includes(word)) words.push(word);
        break;
      }
  return words.length ? ` (${words.join(", ")})` : "";
}

function dedupe<T>(items: T[], key: (item: T) => string) {
  const seen = new Set<string>();
  return items.filter((item) => {
    const k = key(item);
    if (seen.has(k)) return false;
    seen.add(k);
    return true;
  });
}

function sourceKey(source: FindingSource) {
  return `${source.name}|${source.url ?? ""}|${source.date ?? ""}`;
}
function mergeSources(...lists: (FindingSource[] | undefined)[]) {
  return dedupe(
    lists.flatMap((list) => list ?? []),
    sourceKey,
  );
}

/** One finding per classifier code, however many register records stand behind it. */
function encumbranceFindings(
  items: EncumbranceInput[],
  source: FindingSource,
): Tagged[] {
  const byCode = new Map<string, EncumbranceInput[]>();
  for (const item of items)
    byCode.set(item.code, [...(byCode.get(item.code) ?? []), item]);
  return [...byCode].map(([code, rows]) => {
    const first = rows[0];
    const explanation = explainEncumbrance(code, first.name);
    const areas = rows.map(encumbranceAreaM2);
    const total = areas.every((a) => a !== null)
      ? areas.reduce<number>((sum, a) => sum + (a ?? 0), 0)
      : null;
    const facts: FindingFact[] = [];
    if (rows.length > 1)
      facts.push({ label: "Ieraksti", value: String(rows.length) });
    for (const row of rows) {
      const parts = [
        row.number && `Nr. ${row.number}`,
        row.date && `izveidots ${formatDate(row.date)}`,
      ].filter(Boolean);
      if (parts.length)
        facts.push({
          label:
            rows.length > 1 ? `Ieraksts ${row.number || row.date}` : "Reģistrā",
          value: parts.join(" · "),
        });
    }
    const date = rows
      .map((row) => row.date)
      .filter(Boolean)
      .sort()
      .pop();
    return {
      id: `enc-${code}`,
      title: explanation.title,
      severity: explanation.severity,
      codes: [code],
      official: [capitalise(first.name)],
      areaM2: total,
      basis: explanation.basis,
      facts,
      sources: [{ ...source, date: source.date ?? date ?? null }],
      parts: [],
      rank: rankOf(code),
      merge: explanation.merge,
      topic: explanation.topic,
    };
  });
}

function factOf(item: CheckItem, label: string) {
  return item.facts.find((fact) => fact.label === label)?.value ?? "";
}

function planningSource(check: Check, item: CheckItem): FindingSource {
  return {
    name: check.source.name,
    url: item.url ?? check.source.url ?? null,
    licence: "CC0",
    date: factOf(item, "Datu izmaiņas") || null,
  };
}

function documentFacts(item: CheckItem): FindingFact[] {
  const facts = item.facts
    .filter((fact) =>
      [
        "Teritorija",
        "Plānošanas dokuments",
        "Dokumenta ID",
        "Dokumenta datums no",
        "Apstiprināts",
        "Datu izmaiņas",
        "Piezīmes",
      ].includes(fact.label),
    )
    .map((fact) => ({ ...fact }));
  return facts;
}

/** TAPIS restriction items repeat the cadastral classifier; the document is added to the match. */
function addRestrictions(
  findings: Tagged[],
  check: Check | undefined,
): Tagged[] {
  if (!check || check.status !== "found") return findings;
  for (const item of check.items) {
    const code = factOf(item, "Kods");
    const existing = code
      ? findings.find((f) => f.codes.includes(code) && f.id.startsWith("enc-"))
      : undefined;
    const facts = documentFacts(item);
    const link = item.url
      ? { href: item.url, label: "Atvērt plānošanas dokumentu" }
      : undefined;
    if (existing) {
      existing.facts = dedupe(
        [...existing.facts, ...facts],
        (f) => `${f.label}|${f.value}`,
      );
      existing.link ??= link;
      existing.sources = mergeSources(existing.sources, [
        planningSource(check, item),
      ]);
      continue;
    }
    const official = item.title;
    const explanation = explainEncumbrance(code, official);
    const known = findings.find((f) => f.id === `plan-${code || official}`);
    if (known) {
      known.facts = dedupe(
        [...known.facts, ...facts],
        (f) => `${f.label}|${f.value}`,
      );
      continue;
    }
    findings.push({
      id: `plan-${code || official}`,
      title: explanation.title,
      severity: explanation.severity,
      codes: code ? [code] : [],
      official: [official],
      areaM2: null,
      basis: explanation.basis,
      facts,
      link,
      sources: [planningSource(check, item)],
      parts: [],
      rank: code ? rankOf(code) : 10,
      merge: explanation.merge,
      topic: explanation.topic,
    });
  }
  return findings;
}

function territoryFindings(check: Check | undefined, kind: string): Tagged[] {
  if (!check || check.status !== "found") return [];
  return dedupe(
    check.items.map((item): Tagged => {
      const code = factOf(item, "Kods");
      const index = factOf(item, "Apzīmējums");
      const explanation = explainPlanning(code, item.title);
      return {
        id: `${kind}-${code || item.id}`,
        title: explanation.title,
        severity: explanation.severity,
        codes: code ? [code] : [],
        official: [index ? `${index} · ${item.title}` : item.title],
        areaM2: null,
        basis: explanation.basis,
        facts: documentFacts(item),
        link: item.url
          ? { href: item.url, label: "Atvērt plānošanas dokumentu" }
          : undefined,
        sources: [planningSource(check, item)],
        parts: [],
        rank: 7,
        merge: explanation.merge,
      };
    }),
    (finding) => finding.id,
  );
}

function planFindings(check: Check | undefined, kind: "detailed" | "local") {
  if (!check || check.status !== "found") return [];
  const word = kind === "detailed" ? "detālplānojuma" : "lokālplānojuma";
  return check.items.map((item): Tagged => {
    const name = factOf(item, "Plānošanas dokuments") || item.title;
    return {
      id: `${kind}-plan-${item.id}`,
      title: `Ietilpst spēkā esoša ${word} teritorijā — apbūves nosacījumus nosaka šis plānojums (${name}).`,
      severity: 1,
      codes: [],
      official: [name],
      areaM2: null,
      basis: "Teritorijas attīstības plānošanas likums",
      facts: documentFacts(item),
      link: item.url
        ? { href: item.url, label: "Atvērt plānošanas dokumentu" }
        : undefined,
      sources: [planningSource(check, item)],
      parts: [],
      rank: 7,
    };
  });
}

/** Point checks that find something worth a line: protected monuments, valuable trees. */
function natureCheckFindings(check: Check | undefined): Tagged[] {
  if (!check || check.status !== "found") return [];
  return [
    {
      id: `check-${check.id}`,
      title: `${check.summary}.`,
      severity: check.severity >= 2 ? 2 : 1,
      codes: [],
      official: check.items.map((item) => item.title),
      areaM2: null,
      facts: check.items.flatMap((item) => item.facts).slice(0, 8),
      sources: [
        {
          name: check.source.name,
          url: check.source.url ?? null,
          licence: null,
          date: null,
        },
      ],
      parts: [],
      rank: 2,
    },
  ];
}

/** BIS construction cases around the point (new buildings, reconstruction, demolition). */
function constructionFindings(check: Check | undefined): Tagged[] {
  if (!check || check.status !== "found") return [];
  return [
    {
      id: `check-${check.id}`,
      title: `${check.label} tuvumā: ${lowerFirst(check.summary)} — pēc BIS atvērtajiem datiem; tie neapliecina pašreiz notiekošus būvdarbus.`,
      severity: 1,
      codes: [],
      official: check.items.map((item) => item.title),
      areaM2: null,
      facts: check.items.flatMap((item) => item.facts).slice(0, 8),
      sources: [
        {
          name: check.source.name,
          url: check.source.url ?? null,
          licence: "CC0",
          date: null,
        },
      ],
      parts: [],
      rank: 12,
    },
  ];
}

const RISK_LABELS: Record<string, string> = {
  heritage: "kultūras mantojums",
  noise: "troksnis",
  flood: "plūdi",
  pollutionHistorical: "piesārņojums",
  degradedBuildings: "degradētas būves",
  nature: "dabas aizsardzība",
};
const PART_TOPIC: Record<string, string> = {
  "Kultūras piemineklis": "monument",
  "UNESCO pasaules mantojums": "unesco",
  "Aizsardzības zona ap pieminekli": "monument-zone",
  "Reizi 10 gados (10 %)": "flood10",
  "Kadastra atzīmes": "nature-cadastre",
};

function riskFinding(row: RiskRow, part: RiskPart): Tagged | null {
  const value = part.value ?? "";
  const date = part.date ?? null;
  const shownDate = formatDate(date ?? "");
  const sources = row.sources.map((source) => ({
    name: source.name,
    url: source.url,
    licence: source.licence,
    date: source.date,
  }));
  const common = {
    id: `risk-${row.id}-${part.label}`,
    codes: [] as string[],
    areaM2: null,
    facts: [
      {
        label: part.label,
        value: value + (shownDate ? ` · ${shownDate}` : ""),
      },
      ...(row.note ? [{ label: "Signāla slieksnis", value: row.note }] : []),
    ],
    sources,
    parts: [] as Finding[],
    topic: PART_TOPIC[part.label],
  };
  switch (row.id) {
    case "heritage":
      return {
        ...common,
        title:
          part.label === "UNESCO pasaules mantojums"
            ? "Iekļauts UNESCO pasaules mantojuma sarakstā — darbiem vajag saskaņojumu ar Nacionālo kultūras mantojuma pārvaldi."
            : part.label === "Kultūras piemineklis"
              ? `${value ? `${capitalise(value)} — ` : "Kultūras piemineklis — "}darbiem vajag saskaņojumu ar Nacionālo kultūras mantojuma pārvaldi.`
              : "Kultūras pieminekļa aizsardzības zona — būvniecībai parasti vajag saskaņojumu ar Nacionālo kultūras mantojuma pārvaldi.",
        severity: 2,
        official: [value || part.label],
        basis:
          part.label === "Aizsardzības zona ap pieminekli"
            ? "Aizsargjoslu likums, 8. un 38. pants"
            : "Likums “Par kultūras pieminekļu aizsardzību”",
        rank: 1,
      };
    case "noise":
      return {
        ...common,
        title: `Troksnis ${value} — virs 55 dB dienā vai 50 dB naktī (${part.label}); pēc 2021. gada stratēģiskajām kartēm, nevis mērījumiem.`,
        severity: 1,
        official: [`${part.label}: ${value}`],
        rank: 6,
      };
    case "flood": {
      const ten = /10 %/.test(part.label);
      return {
        ...common,
        title: ten
          ? "Applūstoša teritorija (applūst vidēji reizi 10 gados) — būvniecība šeit ir ierobežota."
          : `Modelēta applūstoša teritorija (${part.label.toLocaleLowerCase("lv")}) — plūdu risks pēc LVĢMC kartēm.`,
        severity: 2,
        official: [`${part.label}${value ? ` · ${value}` : ""}`],
        basis: ten ? "Aizsargjoslu likums, 7. un 37. pants" : undefined,
        rank: 3,
      };
    }
    case "pollutionHistorical":
      return {
        ...common,
        title: `Piesārņota vieta tuvumā — ${value ? `${value}; ` : ""}pati par sevi ierobežojumu neuzliek, bet vērts pārbaudīt.`,
        severity: 1,
        official: [value || part.label],
        rank: 6,
      };
    case "degradedBuildings":
      return {
        ...common,
        title: `Degradēta būve tuvumā — ${value ? `${value}; ` : ""}pašvaldības klasifikācija, ierobežojumu neuzliek.`,
        severity: 1,
        official: [value || part.label],
        rank: 6,
      };
    case "nature":
      return {
        ...common,
        title: `Atrodas īpaši aizsargājamā dabas teritorijā (${value}) — saimnieciskajai darbībai ir ierobežojumi, ko nosaka teritorijas noteikumi.`,
        severity: 2,
        official: [value || part.label],
        basis: "Likums “Par īpaši aizsargājamām dabas teritorijām”",
        rank: 2,
      };
    default:
      return null;
  }
}

function mark(label: string, date: string, scope: string): Tagged {
  return {
    id: `mark-${label}`,
    title: `Kadastra atzīme: ${lowerFirst(label)}.`,
    severity: 1,
    codes: [],
    official: [label],
    areaM2: null,
    facts: [
      ...(date ? [{ label: "Atzīmes datums", value: date }] : []),
      ...(scope === "property"
        ? [{ label: "Attiecas uz", value: "nekustamo īpašumu" }]
        : []),
    ],
    sources: [CADASTRE_SOURCE],
    parts: [],
    rank: 12,
  };
}

function merge(findings: Tagged[]): { items: Finding[]; technical: Finding[] } {
  const items: Finding[] = [];
  const technical: Finding[] = [];
  const groups = new Map<string, Tagged[]>();
  for (const finding of findings) {
    if (finding.merge === "technical") {
      technical.push(finding);
      continue;
    }
    if (finding.merge && MERGED[finding.merge])
      groups.set(finding.merge, [
        ...(groups.get(finding.merge) ?? []),
        finding,
      ]);
    else items.push(finding);
  }
  for (const [key, parts] of groups) {
    if (parts.length === 1) {
      items.push(parts[0]);
      continue;
    }
    const config = MERGED[key];
    const sorted = [...parts].sort(
      (a, b) => b.severity - a.severity || a.rank - b.rank,
    );
    const area = sorted.every((part) => part.areaM2 !== null)
      ? sorted.reduce((sum, part) => sum + (part.areaM2 ?? 0), 0)
      : null;
    items.push({
      id: `group-${key}`,
      title: config.title(sorted),
      severity: Math.max(...sorted.map((part) => part.severity)) as Severity,
      codes: sorted.flatMap((part) => part.codes),
      official: sorted.flatMap((part) => part.official),
      areaM2: area,
      basis: config.basis,
      facts: [],
      sources: mergeSources(...sorted.map((part) => part.sources)),
      parts: sorted,
      rank: config.rank,
    });
  }
  return { items, technical };
}

function riskQuiet(rows: RiskRow[]) {
  const clear: QuietEntry[] = [];
  const nodata: QuietEntry[] = [];
  const unavailable: QuietEntry[] = [];
  for (const row of rows) {
    if (row.id === "zone") continue;
    const label = RISK_LABELS[row.id] ?? lowerFirst(row.label);
    const detail = (parts: RiskPart[]) =>
      parts.map((part) => ({
        label: part.label,
        value: part.value ?? "",
        state: part.state,
        date: part.date ?? undefined,
      }));
    const quiet = row.parts.filter((p) => p.state === "clear");
    const none = row.parts.filter((p) => p.state === "nodata");
    const down = row.parts.filter((p) => p.state === "unavailable");
    const signalled = row.parts.some((p) => p.state === "signal");
    const make = (
      state: QuietEntry["state"],
      parts: RiskPart[],
      suffix = "",
    ): QuietEntry => ({
      id: `${row.id}-${state}`,
      label: signalled && suffix ? suffix : label,
      state,
      detail: detail(parts),
      note: row.note,
    });
    // A row with a signal still lists its other, quiet parts under their own names.
    const named = (parts: RiskPart[]) =>
      signalled ? parts.map((p) => lowerFirst(p.label)).join(", ") : "";
    if (quiet.length) clear.push(make("clear", quiet, named(quiet)));
    if (none.length) nodata.push(make("nodata", none, named(none)));
    if (down.length) unavailable.push(make("unavailable", down, named(down)));
  }
  return { clear, nodata, unavailable };
}

const PLANNING_CHECKS: [string, string][] = [
  ["restrictions", "plānošanas dokumentu apgrūtinājumi"],
  ["specialConditions", "teritorijas ar īpašiem noteikumiem"],
  ["riskZones", "plānošanas riska teritorijas"],
  ["localPlans", "lokālplānojumi"],
  ["detailedPlans", "detālplānojumi"],
  ["newBuildings", "jaunbūvju lietas tuvumā"],
  ["reconstruction", "pārbūvju lietas tuvumā"],
  ["demolition", "nojaukšanas lietas tuvumā"],
];

function planningQuiet(checks: Check[]) {
  const clear: QuietEntry[] = [];
  const nodata: QuietEntry[] = [];
  const unavailable: QuietEntry[] = [];
  for (const [id, label] of PLANNING_CHECKS) {
    const check = checks.find((c) => c.id === id);
    if (!check || check.status === "found") continue;
    const entry: QuietEntry = {
      id: `plan-${id}`,
      label,
      state:
        check.status === "clear"
          ? "clear"
          : check.status === "outside"
            ? "nodata"
            : "unavailable",
      detail: [
        {
          label: check.label,
          value: check.summary,
          state: check.status === "clear" ? "clear" : "nodata",
        },
      ],
      note: check.caveat,
    };
    (entry.state === "clear"
      ? clear
      : entry.state === "nodata"
        ? nodata
        : unavailable
    ).push(entry);
  }
  return { clear, nodata, unavailable };
}

/** The zone line from the risk rows, enriched with the planning document when TAPIS has one. */
function zoneFinding(risks: PropertyRisks | null | undefined, checks: Check[]) {
  const row = risks?.rows.find((r) => r.id === "zone");
  const part = row?.parts.find((p) => p.value);
  const check = checks.find((c) => c.id === "zoning" && c.status === "found");
  const item = check?.items[0];
  const text =
    part?.value ??
    (item
      ? factOf(item, "Apzīmējums") &&
        `${factOf(item, "Apzīmējums")} · ${item.title}`
      : "");
  if (!text) return null;
  const zone = explainZone(text);
  return {
    id: "zone",
    title: `Teritorijas plānojumā noteikta izmantošana: ${zone.text}${zone.index ? ` (${zone.index})` : ""}.`,
    severity: 0,
    codes: item ? [factOf(item, "Kods")].filter(Boolean) : [],
    official: [text],
    areaM2: null,
    basis: "Teritorijas attīstības plānošanas likums",
    facts: [
      ...(part?.date
        ? [{ label: "Datu datums", value: formatDate(part.date) }]
        : []),
      ...(item ? documentFacts(item) : []),
    ],
    link: item?.url
      ? { href: item.url, label: "Atvērt plānošanas dokumentu" }
      : undefined,
    sources: [
      ...(row?.sources.map((s) => ({ ...s })) ?? []),
      ...(check && item ? [planningSource(check, item)] : []),
    ],
    parts: [],
    rank: 20,
  } satisfies Finding;
}

export function buildFindings(input: FindingsInput): Findings {
  const checks = input.checks ?? [];
  const byId = (id: string) => checks.find((check) => check.id === id);
  const tagged: Tagged[] = [];
  const source = input.encumbranceSource ?? CADASTRE_SOURCE;
  tagged.push(...encumbranceFindings(input.encumbrances ?? [], source));
  addRestrictions(tagged, byId("restrictions"));
  const detailedPlans = planFindings(byId("detailedPlans"), "detailed");
  tagged.push(...detailedPlans, ...planFindings(byId("localPlans"), "local"));
  tagged.push(
    ...territoryFindings(byId("specialConditions"), "tin").filter(
      // "Spēkā esoša detālplānojuma teritorija" says what the plan item already says.
      (finding) => !(detailedPlans.length && finding.codes.includes("1020101")),
    ),
    ...territoryFindings(byId("riskZones"), "risk-zone"),
    ...natureCheckFindings(byId("natureMonuments")),
    ...natureCheckFindings(byId("notableTrees")),
    ...constructionFindings(byId("newBuildings")),
    ...constructionFindings(byId("reconstruction")),
    ...constructionFindings(byId("demolition")),
  );
  const topics = new Set(tagged.flatMap((f) => (f.topic ? [f.topic] : [])));
  for (const row of input.risks?.rows ?? [])
    for (const part of row.parts) {
      if (part.state !== "signal") continue;
      const finding = riskFinding(row, part);
      // The cadastral encumbrance behind this signal is already listed.
      if (!finding || (finding.topic && topics.has(finding.topic))) continue;
      tagged.push(finding);
    }
  for (const item of input.marks ?? [])
    tagged.push(mark(item.label, item.date, item.scope));
  if (input.flags?.unauthorised)
    tagged.push(mark("patvaļīga būvniecība ēkas nosaukumā", "", "building"));
  if (input.flags?.notForLandBook)
    tagged.push(
      mark("dati nav izmantojami ierakstīšanai zemesgrāmatā", "", "building"),
    );
  const { items, technical } = merge(tagged);
  const zone = zoneFinding(input.risks, checks);
  if (zone) items.push(zone);
  items.sort((a, b) => b.severity - a.severity || a.rank - b.rank);
  const risk = riskQuiet(input.risks?.rows ?? []);
  const planning = planningQuiet(checks);
  return {
    items,
    clear: [...risk.clear, ...planning.clear],
    nodata: [...risk.nodata, ...planning.nodata],
    unavailable: [...risk.unavailable, ...planning.unavailable],
    technical,
    sources: mergeSources(
      ...items.map((item) => item.sources),
      ...technical.map((item) => item.sources),
    ),
  };
}

/** "10 pārbaudes bez atzīmēm · 1 bez datiem": counts only; the names open below it. */
export function quietLine(findings: Findings) {
  const count = (entries: QuietEntry[]) =>
    new Set(entries.map((entry) => entry.label)).size;
  const clear = count(findings.clear);
  const parts = [
    clear && `${clear} ${plural(clear, "pārbaude", "pārbaudes")} bez atzīmēm`,
    findings.nodata.length && `${count(findings.nodata)} bez datiem`,
    findings.unavailable.length &&
      `${count(findings.unavailable)} neizdevās pārbaudīt`,
  ].filter(Boolean);
  return parts.join(" · ");
}

export function areaText(areaM2: number | null) {
  return areaM2 === null ? "" : `${money(areaM2)} m²`;
}
