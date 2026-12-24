/**
 * TOP companies (/top): URL state and the wording of ranks, ties and coverage.
 * The API owns ranking and cohort membership; this module only presents them.
 */
import { money, number, plural } from "./format.ts";

const metricKeys = [
  "turnover",
  "profit_after_tax",
  "employees",
  "assets",
  "equity",
] as const;
export type MetricKey = (typeof metricKeys)[number];
export type RankingStatus = "active" | "all";

export type RankingFilters = {
  metric: MetricKey;
  /** Empty: the API's default reporting year. */
  year: string;
  /** Dot-free NACE prefix, any level; empty: all industries. */
  industry: string;
  /** Three-digit municipality code (VID ATVK prefix); empty: all of Latvia. */
  municipality: string;
  status: RankingStatus;
};

export type RankingMetric = {
  key: MetricKey;
  label: string;
  unit: "EUR" | "persons";
  /** A cohort share is meaningful (additive values; the total sums the non-negative ones). */
  share: boolean;
  /** Reporting years with at least one rankable value of this metric, newest first. */
  years?: number[];
};
export type Municipality = {
  code: string;
  name: string | null;
  companies: number;
  active_companies: number;
  label_agreement: number;
};
export type RankingItem = {
  registration_number: string;
  name: string;
  status: string;
  industry: string | null;
  industry_name: string | null;
  industry_year: string | null;
  territory: string | null;
  report_id: string;
  value: number;
  rank: number;
  tied: boolean;
  share: number | null;
};
export type Coverage = {
  cohort: number;
  with_report: number;
  ranked: number;
  without_report: number;
  without_value: number;
  without_industry: { companies: number; with_report: number };
  without_municipality: { companies: number; with_report: number };
};
export type RankingResult = {
  metric: RankingMetric;
  year: number;
  status: RankingStatus;
  limit: number;
  industry: { code: string; name: string | null } | null;
  municipality: { code: string; name: string | null } | null;
  items: RankingItem[];
  tie_continues: boolean;
  boundary_ties: number | null;
  ranking_method: string;
  coverage: Coverage;
  cohort_total: number | null;
  basis: {
    municipality_code_source: "discovery_index" | "source_records";
    classification_years: number[];
  };
  snapshot_at: string;
};

export const defaultFilters: RankingFilters = {
  metric: "turnover",
  year: "",
  industry: "",
  municipality: "",
  status: "active",
};

export const rankingStatusOptions = [
  { value: "active", label: "Aktīvie" },
  { value: "all", label: "Visi statusi" },
];

/** Filters from a query string; unknown or malformed values fall back to defaults. */
export function parseRankingQuery(query: string): RankingFilters {
  const params = new URLSearchParams(query);
  const metric = params.get("metric") || "";
  const year = params.get("year") || "";
  const industry = (params.get("industry") || "").replaceAll(".", "");
  const municipality = params.get("municipality") || "";
  return {
    metric: (metricKeys as readonly string[]).includes(metric)
      ? (metric as MetricKey)
      : defaultFilters.metric,
    year: /^\d{4}$/.test(year) ? year : "",
    industry: /^\d{1,4}$/.test(industry) ? industry : "",
    municipality: /^\d{3}$/.test(municipality) ? municipality : "",
    status: params.get("status") === "all" ? "all" : "active",
  };
}

/** A canonical query string: fixed key order, defaults omitted (shareable links stay short). */
export function rankingQuery(filters: RankingFilters) {
  const params = new URLSearchParams();
  if (filters.metric !== defaultFilters.metric)
    params.set("metric", filters.metric);
  if (filters.year) params.set("year", filters.year);
  if (filters.industry) params.set("industry", filters.industry);
  if (filters.municipality) params.set("municipality", filters.municipality);
  if (filters.status !== defaultFilters.status)
    params.set("status", filters.status);
  return params.toString();
}

/** A shared position is shown as "=2" (standard competition ranking: 1, 2, =2, 4). */
export const rankLabel = (item: Pick<RankingItem, "rank" | "tied">) =>
  item.tied ? `=${item.rank}` : String(item.rank);

export const rankDescription = (item: Pick<RankingItem, "rank" | "tied">) =>
  item.tied ? `Dalīta ${item.rank}. vieta` : `${item.rank}. vieta`;

export const metricValue = (
  value: number | null,
  unit: RankingMetric["unit"],
) => (unit === "EUR" ? money(value, "EUR") : number(value, 1));

/** "12,4 %"; positive shares below 0.1 % are "< 0,1 %" rather than a misleading zero. */
export function shareLabel(share: number | null) {
  if (share == null) return "";
  if (share > 0 && share < 0.001) return "< 0,1 %";
  return `${number(share * 100, 1)} %`;
}

/** A share's bar as a CSS width, against the largest share in the list. */
export function shareBarWidth(share: number, items: RankingItem[]) {
  const top = Math.max(0, ...items.map((item) => item.share ?? 0));
  return `${top ? Math.max((share / top) * 100, 1) : 0}%`;
}

export const municipalityLabel = (
  municipality: Pick<Municipality, "code" | "name"> | null | undefined,
) =>
  !municipality
    ? "Visa Latvija"
    : municipality.name || `ATVK ${municipality.code}…`;

/** "Visas nozares · Visa Latvija · aktīvie uzņēmumi": who is being compared. */
export function cohortDescription(
  filters: RankingFilters,
  municipalities: Municipality[],
  result: RankingResult | null,
) {
  return [
    industryText(filters.industry, result),
    municipalityText(filters.municipality, municipalities, result),
    filters.status === "active" ? "aktīvie uzņēmumi" : "visi statusi",
  ].join(" · ");
}

function industryText(code: string, result: RankingResult | null) {
  if (!code) return "Visas nozares";
  const name = result?.industry?.code === code && result.industry.name;
  return name ? `${name} (NACE ${code})` : `NACE ${code}`;
}

function municipalityText(
  code: string,
  municipalities: Municipality[],
  result: RankingResult | null,
) {
  if (!code) return municipalityLabel(null);
  const listed = municipalities.find((option) => option.code === code);
  const loaded =
    result?.municipality?.code === code ? result.municipality : null;
  return municipalityLabel(listed ?? loaded ?? { code, name: null });
}

/** After "no" ("no 1 uzņēmuma", "no 5 uzņēmumiem"). */
const companiesFrom = (count: number) =>
  `${number(count)} ${plural(count, "uzņēmuma", "uzņēmumiem")}`;
/** Dative ("1 uzņēmumam nav", "5 uzņēmumiem nav"). */
const companiesDative = (count: number) =>
  `${number(count)} ${plural(count, "uzņēmumam", "uzņēmumiem")}`;
const companiesNominative = (count: number) =>
  `${number(count)} ${plural(count, "uzņēmums", "uzņēmumi")}`;

/** The headline coverage sentence: how many are listed out of how many comparable. */
export function coverageSummary(result: RankingResult) {
  const { coverage, items, year } = result;
  if (!coverage.ranked)
    return `Šajā kohortā nav neviena uzņēmuma ar ${year}. gada individuālo pārskatu (EUR), kurā būtu norādīts šis rādītājs.`;
  const shown =
    items.length === 1 && coverage.ranked === 1
      ? "Rādīts vienīgais uzņēmums"
      : items.length === coverage.ranked
        ? `Rādīti visi ${companiesNominative(items.length)}`
        : `Rādīti ${number(items.length)} no ${companiesFrom(coverage.ranked)}`;
  return `${shown} ar ${year}. gada individuālo pārskatu (EUR).`;
}

/** Who is not in the ranking and why: no comparable report, no value, no NACE or ATVK code. */
export function coverageDetails(result: RankingResult) {
  const { coverage, year, status, industry, municipality } = result;
  const lines: string[] = [];
  const scope =
    status === "active" ? plural(coverage.cohort, "aktīvs ", "aktīvi ") : "";
  const cohort = `${number(coverage.cohort)} ${scope}${plural(coverage.cohort, "uzņēmums", "uzņēmumi")}`;
  lines.push(
    !coverage.cohort
      ? `Kohortā nav neviena ${status === "active" ? "aktīva " : ""}uzņēmuma.`
      : coverage.without_report
        ? `Kohortā ir ${cohort}; ${number(coverage.without_report)} no tiem nav salīdzināma ${year}. gada pārskata.`
        : `Kohortā ir ${cohort}; visiem ir salīdzināms ${year}. gada pārskats.`,
  );
  if (coverage.without_value)
    lines.push(
      `${number(coverage.without_value)} pārskatos šis rādītājs nav norādīts vai tā mērogs nav zināms — tie nav ierindoti.`,
    );
  const noIndustry = coverage.without_industry.with_report;
  if (noIndustry)
    lines.push(
      industry
        ? `${companiesDative(noIndustry)} ar ${year}. gada pārskatu nav VID NACE koda — tie nav iekļauti nevienā nozarē.`
        : `${companiesDative(noIndustry)} ar ${year}. gada pārskatu nav VID NACE koda; sarakstā tie ir, bet pēc nozares tos atlasīt nevar.`,
    );
  const noMunicipality = coverage.without_municipality.with_report;
  if (noMunicipality)
    lines.push(
      municipality
        ? `${companiesDative(noMunicipality)} ar ${year}. gada pārskatu nav VID ATVK koda — tie nav iekļauti nevienā pašvaldībā.`
        : `${companiesDative(noMunicipality)} ar ${year}. gada pārskatu nav VID ATVK koda; pašvaldību sarakstos tie neparādās.`,
    );
  return lines;
}

/** Explains a tie that continues past the last listed company. */
export function tieNote(result: RankingResult) {
  const last = result.items.at(-1);
  if (!result.tie_continues || !last) return "";
  const listed = result.items.filter(
    (item) => item.value === last.value,
  ).length;
  const total = result.boundary_ties ?? listed;
  const hidden = Math.max(total - listed, 0);
  return `Vērtība ${metricValue(last.value, result.metric.unit)} (dalīta ${last.rank}. vieta) ir vēl ${companiesDative(hidden)}, kas sarakstā neietilpst. Vienādu vērtību secība ir pēc reģistrācijas numura un neko neizsaka.`;
}
