/**
 * "Rādītāji": where a company sits among its industry peers, per metric.
 *
 * Values and distributions come from `/api/v1/companies/{id}/industry-ratios`
 * (backend/atlas/companies/industry_ratios.py), which computes every metric with one
 * definition for the company and its peers from the same filing rule: the
 * last individual EUR report covering exactly the calendar year. This module
 * only explains those numbers (labels, units, formulas with the company's
 * inputs, missing-data reasons) and lays out the shared distribution strip.
 *
 * Unknown values stay unknown: a missing input, an invalid denominator or a
 * missing previous year yields "nav datu" with a reason, never a zero or a
 * position in the distribution.
 */
import { compactNumber, date, number } from "./format.ts";
import { signedNumber } from "./financial-highlights.ts";

export type RatioKey =
  | "turnover"
  | "profit_after_tax"
  | "employees"
  | "margin"
  | "return_on_assets"
  | "current_ratio"
  | "cash_ratio"
  | "equity_ratio"
  | "receivables_vs_turnover_growth"
  | "gross_margin_change"
  | "cash_conversion";

export type RatioGroup =
  "size" | "profitability" | "liquidity" | "capital" | "earnings_quality";

export type RatioUnit = "EUR" | "persons" | "percent" | "times" | "pp";

export type RatioReason =
  | "missing_report"
  | "missing_input"
  | "invalid_denominator"
  | "invalid_input"
  | "missing_previous"
  | "base_too_small"
  | "no_gross_profit"
  | "no_cost_of_sales"
  | "no_cash_flow"
  | "non_positive_profit";

export type InputKey =
  | "turnover"
  | "employees"
  | "profit_after_tax"
  | "assets"
  | "equity"
  | "current_assets"
  | "current_liabilities"
  | "cash"
  | "receivables"
  | "gross_profit"
  | "cost_of_sales"
  | "previous_receivables"
  | "previous_gross_profit"
  | "previous_cost_of_sales"
  | "operating_cash_flow"
  | "previous_turnover";

export type RatioMetric = {
  key: RatioKey;
  group: RatioGroup;
  unit: RatioUnit;
  /** Peers with a value. */
  count: number;
  /** Peers in the cohort without a value. */
  missing_count: number;
  missing_reasons: Partial<Record<RatioReason, number>>;
  /** Quantiles and position are null below `min_distribution_count` peers. */
  p10: number | null;
  q1: number | null;
  median: number | null;
  q3: number | null;
  p90: number | null;
  selected_value: number | null;
  selected_percentile: number | null;
  selected_reason: RatioReason | null;
};

export type IndustryRatios = {
  registration_number: string;
  year: number;
  previous_year: number;
  scope: "class" | "division";
  industry: string;
  similar: boolean;
  size_range: { min: number; max: number } | null;
  snapshot_at: string;
  basis: "individual_calendar_year_EUR";
  status: "active";
  selected_excluded: true;
  quantile_method: "linear_n_minus_1";
  percentile_method: "midrank";
  min_distribution_count: number;
  population_count: number;
  company: {
    status: string;
    report_id: string | null;
    previous_report_id: string | null;
    inputs: Partial<Record<InputKey, number | null>>;
  };
  metrics: RatioMetric[];
  reason?: "missing_industry" | "missing_size_reference" | "cohort_too_large";
};

export const GROUPS: { key: RatioGroup; label: string }[] = [
  { key: "size", label: "Apjoms" },
  { key: "profitability", label: "Rentabilitāte" },
  { key: "liquidity", label: "Likviditāte" },
  { key: "capital", label: "Kapitāla struktūra" },
  { key: "earnings_quality", label: "Peļņas kvalitāte" },
];

type Definition = {
  label: string;
  formula: string;
  inputs: InputKey[];
  notes: string[];
};

const PROFIT_NOTE =
  "Izmantota peļņa pēc nodokļa, nevis pārskata gada peļņa pēc ārkārtas dividendēm un citiem koriģējumiem.";
const YEAR_END_NOTE =
  "Bilances posteņi ir uz gada beigām, nevis gada vidējie atlikumi.";

export const DEFINITIONS: Record<RatioKey, Definition> = {
  turnover: {
    label: "Apgrozījums",
    formula: "Neto apgrozījums",
    inputs: ["turnover"],
    notes: [],
  },
  profit_after_tax: {
    label: "Peļņa pēc nodokļa",
    formula: "Peļņa / zaudējumi pēc nodokļa",
    inputs: ["profit_after_tax"],
    notes: [PROFIT_NOTE],
  },
  employees: {
    label: "Darbinieki",
    formula: "Vidējais darbinieku skaits gada pārskatā",
    inputs: ["employees"],
    notes: ["No tā paša gada pārskata, nevis jaunākā VID ceturkšņa."],
  },
  margin: {
    label: "Peļņas marža",
    formula: "Peļņa pēc nodokļa / Neto apgrozījums × 100",
    inputs: ["profit_after_tax", "turnover"],
    notes: ["Aprēķina tikai ar pozitīvu apgrozījumu.", PROFIT_NOTE],
  },
  return_on_assets: {
    label: "Aktīvu atdeve (ROA)",
    formula: "Peļņa pēc nodokļa / Aktīvi kopā × 100",
    inputs: ["profit_after_tax", "assets"],
    notes: ["Aprēķina tikai ar pozitīviem aktīviem.", YEAR_END_NOTE],
  },
  current_ratio: {
    label: "Kopējā likviditāte",
    formula: "Apgrozāmie līdzekļi kopā / Īstermiņa kreditori",
    inputs: ["current_assets", "current_liabilities"],
    notes: ["Aprēķina tikai ar pozitīvu īstermiņa kreditoru summu."],
  },
  cash_ratio: {
    label: "Naudas likviditāte",
    formula: "Nauda / Īstermiņa kreditori",
    inputs: ["cash", "current_liabilities"],
    notes: [
      "Aprēķina tikai ar pozitīvu īstermiņa kreditoru summu un nenegatīvu naudas atlikumu. Īstermiņa vērtspapīri nav ieskaitīti.",
    ],
  },
  equity_ratio: {
    label: "Pašu kapitāla īpatsvars",
    formula: "Pašu kapitāls / Aktīvi kopā × 100",
    inputs: ["equity", "assets"],
    notes: [
      "Negatīvs pašu kapitāls dod negatīvu īpatsvaru. Aprēķina tikai ar pozitīviem aktīviem.",
    ],
  },
  receivables_vs_turnover_growth: {
    label: "Debitoru pieaugums pret apgrozījuma pieaugumu",
    formula:
      "(Debitori: šis gads / iepriekšējais gads − 1) × 100 − (Apgrozījums: šis gads / iepriekšējais gads − 1) × 100",
    inputs: [
      "previous_receivables",
      "receivables",
      "previous_turnover",
      "turnover",
    ],
    notes: [
      "Pozitīva starpība: debitori auguši straujāk par apgrozījumu (vai samazinājušies lēnāk). Tā ir pazīme, ko pārbaudīt, nevis secinājums.",
      "Iepriekšējā gada debitoriem un apgrozījumam jābūt pozitīviem un vismaz 10 reizes lielākiem par pārskata noapaļojuma vienību.",
    ],
  },
  gross_margin_change: {
    label: "Bruto peļņas maržas izmaiņa",
    formula:
      "Bruto peļņa / Neto apgrozījums × 100: šis gads − iepriekšējais gads",
    inputs: [
      "previous_gross_profit",
      "previous_cost_of_sales",
      "previous_turnover",
      "gross_profit",
      "cost_of_sales",
      "turnover",
    ],
    notes: [
      "Bruto peļņa ir tikai peļņas vai zaudējumu aprēķinā pēc funkcijām. Aprēķina tikai, ja abos gados norādītas pārdotās produkcijas ražošanas izmaksas un apgrozījums ir pozitīvs.",
    ],
  },
  cash_conversion: {
    label: "Naudas plūsma pret peļņu",
    formula: "Pamatdarbības neto naudas plūsma / Peļņa pēc nodokļa",
    inputs: ["operating_cash_flow", "profit_after_tax"],
    notes: [
      "Aprēķina tikai ar pozitīvu peļņu un naudas plūsmas pārskatu. Mazie uzņēmumi naudas plūsmas pārskatu parasti neiesniedz, tāpēc salīdzināmo ir maz.",
      "Vērtība zem 1 nozīmē, ka pamatdarbības nauda bija mazāka par peļņu.",
    ],
  },
};

const INPUTS: Record<
  InputKey,
  { label: string; field: string; balance: boolean; previous: boolean }
> = {
  turnover: input("Neto apgrozījums", "income.net_turnover"),
  previous_turnover: input("Neto apgrozījums", "income.net_turnover", true),
  employees: input("Darbinieku skaits", "metadata.employees"),
  profit_after_tax: input(
    "Peļņa / zaudējumi pēc nodokļa",
    "income.income_after_income_taxes",
  ),
  assets: input("Aktīvi kopā", "balance.total_assets"),
  equity: input("Pašu kapitāls", "balance.equity"),
  current_assets: input(
    "Apgrozāmie līdzekļi kopā",
    "balance.total_current_assets",
  ),
  current_liabilities: input(
    "Īstermiņa kreditori",
    "balance.current_liabilities",
  ),
  cash: input("Nauda", "balance.cash"),
  receivables: input("Debitori", "balance.accounts_receivable"),
  previous_receivables: input("Debitori", "balance.accounts_receivable", true),
  gross_profit: input("Bruto peļņa", "income.by_function_gross_profit"),
  previous_gross_profit: input(
    "Bruto peļņa",
    "income.by_function_gross_profit",
    true,
  ),
  cost_of_sales: input(
    "Pārdotās produkcijas ražošanas izmaksas",
    "income.by_function_cost_of_goods_sold",
  ),
  previous_cost_of_sales: input(
    "Pārdotās produkcijas ražošanas izmaksas",
    "income.by_function_cost_of_goods_sold",
    true,
  ),
  operating_cash_flow: input(
    "Pamatdarbības neto naudas plūsma",
    "cash_flow.cfo_dm_net_operating_cash_flow / cfo_im_net_operating_cash_flow",
  ),
};

function input(label: string, field: string, previous = false) {
  return { label, field, balance: field.startsWith("balance."), previous };
}

/** Plain-language reasons, used for the company ("nav datu") and peer counts. */
export function reasonText(reason: RatioReason, year: number) {
  return {
    missing_report: `nav salīdzināma ${year}. gada pārskata`,
    missing_input: "pārskatā nav norādīts kāds no posteņiem",
    invalid_denominator: "saucējs ir nulle vai negatīvs",
    invalid_input: "negatīvs naudas atlikums",
    missing_previous: `nav salīdzināma ${year - 1}. gada pārskata`,
    base_too_small:
      "iepriekšējā gada vērtība ir nulle vai tuvu noapaļojuma precizitātei",
    no_gross_profit: "peļņas vai zaudējumu aprēķins nav pēc funkcijām",
    no_cost_of_sales: "nav norādītas pārdotās produkcijas ražošanas izmaksas",
    no_cash_flow: "nav naudas plūsmas pārskata",
    non_positive_profit: "peļņa pēc nodokļa nav pozitīva",
  }[reason];
}

const NBSP = " ";

/** One formatter per unit, shared by the value, strip labels and the median. */
export function formatValue(
  value: number | null | undefined,
  unit: RatioUnit,
  compact = false,
) {
  if (value == null || !Number.isFinite(value)) return "—";
  switch (unit) {
    case "EUR":
      return compact
        ? `${value < 0 ? "−" : ""}${compactNumber(Math.abs(value), [1, 0, 0])}`
        : `${signedNumber(value)}${NBSP}EUR`;
    case "persons":
      return signedNumber(value, 1);
    case "percent":
      return `${signedNumber(value, 1)}%`;
    case "times":
      return `${signedNumber(value, Math.abs(value) >= 100 ? 0 : 2)}×`;
    case "pp":
      return `${signedNumber(value, 1, true)}${NBSP}pp`;
  }
}

/** "4711" → "47.11", "471" → "47.1"; other codes stay as given. */
export function naceLabel(code: string) {
  return /^\d{3,4}$/.test(code) ? `${code.slice(0, 2)}.${code.slice(2)}` : code;
}

export function cohortDescription(data: IndustryRatios) {
  const parts = [
    `${data.year}. gads`,
    `NACE ${naceLabel(data.industry)} (${data.scope === "class" ? "tā pati nozare" : "nozares divīzija"})`,
    "aktīvi uzņēmumi ar individuālo EUR gada pārskatu par pilnu kalendāro gadu",
  ];
  if (data.size_range)
    parts.push(
      `apgrozījums ${number(Math.ceil(data.size_range.min))}–${number(Math.floor(data.size_range.max))}${NBSP}EUR`,
    );
  return parts.join(" · ");
}

/** Quartile band from the mid-rank percentile: 1 (lowest) … 4 (highest). */
export function quartileBand(percentile: number) {
  return Math.min(4, Math.max(1, Math.ceil(percentile / 25)));
}

export function positionText(metric: RatioMetric) {
  if (metric.selected_percentile == null) return null;
  const band = quartileBand(metric.selected_percentile);
  return `${number(metric.selected_percentile, 0)}. procentile · ${band}. ceturtdaļa`;
}

/** Peers with a value out of the whole cohort ("n = 722 no 927"). */
export function coverageText(metric: RatioMetric) {
  return `n = ${number(metric.count)} no ${number(metric.count + metric.missing_count)}`;
}

export type Strip = {
  /** All positions are percentages of the strip width. */
  whisker: [number, number];
  box: [number, number];
  median: number;
  zero: number | null;
  marker: number | null;
  /** The company's value lies beyond the 10th–90th percentile range shown. */
  overflow: "below" | "above" | null;
};

/**
 * One scale per metric spanning the peers' 10th–90th percentiles (with a
 * small margin). Financial ratios are heavily skewed, so positions use a
 * monotone, symmetric compression around the median: asinh((v − median) / c),
 * with c half the interquartile range. Order is preserved, the middle half
 * stays close to linear and long tails do not squash it. Values beyond the
 * range pin the company's marker to the edge and flag it.
 */
export function stripLayout(metric: RatioMetric): Strip | null {
  const { p10, q1, median, q3, p90 } = metric;
  if (p10 == null || q1 == null || median == null || q3 == null || p90 == null)
    return null;
  const c = (q3 - q1) / 2 || (p90 - p10) / 2 || Math.abs(median) * 0.1 || 1;
  const t = (v: number) => Math.asinh((v - median) / c);
  let low = t(p10),
    high = t(p90);
  if (high - low < 1e-9) {
    low -= 1;
    high += 1;
  }
  const margin = (high - low) * 0.06;
  low -= margin;
  high += margin;
  const at = (v: number) => ((t(v) - low) / (high - low)) * 100;
  const clamp = (v: number) => Math.min(100, Math.max(0, v));
  const own = metric.selected_value;
  let marker: number | null = null,
    overflow: Strip["overflow"] = null;
  if (own != null && metric.selected_percentile != null) {
    const position = at(own);
    marker = clamp(position);
    if (position < 0) overflow = "below";
    else if (position > 100) overflow = "above";
  }
  const zero = at(0);
  return {
    whisker: [at(p10), at(p90)],
    box: [at(q1), at(q3)],
    median: at(median),
    zero: zero > 0 && zero < 100 ? zero : null,
    marker,
    overflow,
  };
}

export type ExplainedInput = {
  key: InputKey;
  label: string;
  field: string;
  period: string;
  value: string;
};

/** Formula with the company's own inputs, in the "Svarīgākais" style. */
export function explain(key: RatioKey, data: IndustryRatios) {
  const definition = DEFINITIONS[key];
  const values = data.company.inputs;
  const inputs: ExplainedInput[] = definition.inputs.map((name) => {
    const meta = INPUTS[name];
    const year = meta.previous ? data.previous_year : data.year;
    const raw = values[name];
    return {
      key: name,
      label: meta.label,
      field: meta.field,
      period: meta.balance ? date(`${year}-12-31`) : String(year),
      value:
        raw == null
          ? "nav norādīts"
          : name === "employees"
            ? signedNumber(raw, 1)
            : `${signedNumber(raw)}${NBSP}EUR`,
    };
  });
  const metric = data.metrics.find((m) => m.key === key);
  const value = metric?.selected_value;
  let result: string | null = null;
  if (value != null && metric) {
    const v = (name: InputKey) => values[name] as number;
    const eur = (name: InputKey) => `${signedNumber(v(name))}${NBSP}EUR`;
    const shown = formatValue(value, metric.unit);
    switch (key) {
      case "margin":
      case "return_on_assets":
      case "equity_ratio":
        result = `${eur(definition.inputs[0])} / ${eur(definition.inputs[1])} × 100 = ${shown}`;
        break;
      case "current_ratio":
      case "cash_ratio":
      case "cash_conversion":
        result = `${eur(definition.inputs[0])} / ${eur(definition.inputs[1])} = ${shown}`;
        break;
      case "receivables_vs_turnover_growth": {
        const receivables =
          (v("receivables") / v("previous_receivables") - 1) * 100;
        const turnover = (v("turnover") / v("previous_turnover") - 1) * 100;
        const change = (n: number) => `${signedNumber(n, 1, true)}%`;
        result = `Debitori ${change(receivables)}, apgrozījums ${change(turnover)}; starpība ${shown}`;
        break;
      }
      case "gross_margin_change": {
        const before =
          (v("previous_gross_profit") / v("previous_turnover")) * 100;
        const after = (v("gross_profit") / v("turnover")) * 100;
        result = `${data.previous_year}: ${formatValue(before, "percent")}, ${data.year}: ${formatValue(after, "percent")}; izmaiņa ${shown}`;
        break;
      }
      default:
        result = shown;
    }
  }
  return {
    label: definition.label,
    formula: definition.formula,
    result,
    inputs,
    notes: definition.notes,
  };
}

export function missingSummary(metric: RatioMetric, year: number) {
  return (Object.entries(metric.missing_reasons) as [RatioReason, number][])
    .filter(([, count]) => count > 0)
    .sort((a, b) => b[1] - a[1])
    .map(([reason, count]) => `${number(count)} — ${reasonText(reason, year)}`);
}
