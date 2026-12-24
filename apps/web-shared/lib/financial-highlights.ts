/**
 * "Svarīgākais": deterministic, source-linked facts for one company's
 * selected annual report. Each highlight states figures and the period they
 * come from; none of them is a risk verdict.
 *
 * Profit measure: profit after income tax (UR `income.income_after_income_taxes`,
 * `Financial.profit_after_tax`). The final annual result (`net_income`,
 * `Financial.profit`) can differ by extraordinary dividends and other
 * adjustments, so it is never substituted when the after-tax value is missing.
 *
 * Comparable period: same report kind (individual/consolidated) and currency,
 * both reports a whole year (364–365 days) and the earlier one ending the day
 * before the later one starts. Calendar year numbers alone are not enough.
 *
 * Missing values (null) are unknown, never zero: a rule whose inputs are
 * missing yields no highlight and is listed in `unavailable` instead.
 */
import type { Financial } from "./types";
import { reportKind } from "./comparison.ts";
import { date, number, plural, reportLabel } from "./format.ts";

export const HIGHLIGHT_VERSION = 1;

export type HighlightKind =
  | "negative_equity"
  | "losses"
  | "working_capital_deficit"
  | "cash_to_current_liabilities"
  | "turnover_change"
  | "profit_change"
  | "extraordinary_dividends";

/** `negative` marks a negative figure or deficit; it is a sign, not a verdict. */
export type HighlightTone = "negative" | "positive" | "neutral";

export type HighlightInput = {
  label: string;
  /** Source statement field, e.g. `balance.equity`. */
  field: string;
  value: number;
  currency: string;
  reportId: string;
  period: string;
};

export type Highlight = {
  kind: HighlightKind;
  tone: HighlightTone;
  text: string;
  /** Balance-sheet date, report period or "2024 → 2025". */
  period: string;
  formula: string;
  result: string;
  inputs: HighlightInput[];
  notes: string[];
  /** Source reports, newest first. */
  reports: Financial[];
};

export type HighlightResult = {
  highlights: Highlight[];
  /** Checks that could not run because inputs are missing or not comparable. */
  unavailable: string[];
};

const DAY = 86400000;
export const finite = (v: unknown): v is number =>
  typeof v === "number" && Number.isFinite(v);
const validDate = (v: string | null): v is string =>
  !!v &&
  /^\d{4}-\d{2}-\d{2}$/.test(v) &&
  Number.isFinite(Date.parse(v)) &&
  new Date(v).toISOString().slice(0, 10) === v;
const days = (r: Financial) =>
  (Date.parse(r.period_end!) - Date.parse(r.period_start!)) / DAY;
export const scale = (r: Financial) =>
  ({ ONES: 1, THOUSANDS: 1000 })[
    String(r.raw?.metadata?.rounded_to_nearest)
  ] as number | undefined;
const usable = (r: Financial) =>
  /^[A-Z]{3}$/.test(r.currency) &&
  validDate(r.period_start) &&
  validDate(r.period_end) &&
  r.period_end >= r.period_start;
export const annual = (r: Financial) =>
  usable(r) && days(r) >= 364 && days(r) <= 365;

/** Typographic minus for negatives; explicit plus only when `signed`. */
export function signedNumber(value: number, digits = 0, signed = false) {
  const text = number(Math.abs(value), digits);
  if (text === number(0, digits)) return text;
  return value < 0 ? `−${text}` : signed ? `+${text}` : text;
}
const figure = (value: number, signed = false) =>
  signedNumber(value, Number.isInteger(value) ? 0 : 2, signed);
const amount = (value: number, currency: string, signed = false) =>
  `${figure(value, signed)} ${currency}`;
const percent = (value: number, signed = false) =>
  `${signedNumber(value, 1, signed)}%`;

/** "2024" for a calendar year, otherwise the exact dates. */
export function periodLabel(r: Financial) {
  return r.period_start === `${r.year}-01-01` &&
    r.period_end === `${r.year}-12-31`
    ? String(r.year)
    : `${date(r.period_start)}–${date(r.period_end)}`;
}

/** Which report a list of findings is about. */
export const reportContext = (r: Financial) =>
  `${periodLabel(r)} · ${reportLabel(r.type)} · ${r.currency}`;
const createdAt = (r: Financial) => String(r.raw?.metadata?.created_at || "");

/** The whole-year report of the same kind and currency ending the day before. */
export function previousComparable(
  current: Financial,
  reports: Financial[],
): Financial | undefined {
  if (!annual(current)) return undefined;
  const end = new Date(Date.parse(current.period_start!) - DAY)
    .toISOString()
    .slice(0, 10);
  return reports
    .filter(
      (r) =>
        r !== current &&
        annual(r) &&
        reportKind(r.type) === reportKind(current.type) &&
        r.currency === current.currency &&
        r.period_end === end,
    )
    .sort(
      (a, b) =>
        createdAt(b).localeCompare(createdAt(a)) ||
        b.id.localeCompare(a.id, undefined, { numeric: true }),
    )[0];
}

const input = (
  label: string,
  field: string,
  value: number,
  r: Financial,
): HighlightInput => ({
  label,
  field,
  value,
  currency: r.currency,
  reportId: r.id,
  // Balance-sheet amounts are stated at the period end date.
  period: field.startsWith("balance.") ? date(r.period_end) : periodLabel(r),
});
const LABEL = {
  equity: ["Pašu kapitāls", "balance.equity"],
  currentAssets: ["Apgrozāmie līdzekļi kopā", "balance.total_current_assets"],
  currentLiabilities: ["Īstermiņa kreditori", "balance.current_liabilities"],
  cash: ["Nauda", "balance.cash"],
  turnover: ["Neto apgrozījums", "income.net_turnover"],
  profit: ["Peļņa / zaudējumi pēc nodokļa", "income.income_after_income_taxes"],
  dividends: ["Ārkārtas dividendes", "income.extra_dividends"],
  netIncome: ["Pārskata gada peļņa / zaudējumi", "income.net_income"],
} as const;

function change(
  kind: "turnover_change" | "profit_change",
  current: Financial,
  previous: Financial,
): Highlight | undefined {
  const key = kind === "turnover_change" ? "turnover" : "profit_after_tax";
  const [label, field] =
    kind === "turnover_change" ? LABEL.turnover : LABEL.profit;
  const now = current[key],
    before = previous[key];
  if (!finite(now) || !finite(before)) return undefined;
  const c = current.currency,
    delta = now - before;
  // Percentages need a positive base clearly above the source rounding unit.
  const precision = Math.max(scale(current) ?? 1, scale(previous) ?? 1);
  const rate =
    before > 0 && before >= precision * 10 ? (delta / before) * 100 : null;
  const name =
    kind === "turnover_change" ? "Apgrozījums" : "Peļņa pēc nodokļiem";
  const versus = `pret ${periodLabel(previous)}${/^\d{4}$/.test(periodLabel(previous)) ? ". gadu" : ""}`;
  const text =
    delta === 0
      ? `${name} ${versus} nemainījās: ${amount(now, c)}.`
      : `${name} ${versus}: ${amount(delta, c, true)}${rate === null ? "" : ` (${percent(rate, true)})`}, no ${figure(before)} līdz ${amount(now, c)}.`;
  const notes: string[] = [];
  if (rate === null && delta !== 0)
    notes.push(
      before <= 0
        ? "Procentu izmaiņa netiek rādīta, jo iepriekšējā perioda vērtība ir nulle vai negatīva."
        : "Procentu izmaiņa netiek rādīta, jo iepriekšējā perioda vērtība ir tuvu avota noapaļojuma precizitātei.",
    );
  if (kind === "profit_change")
    notes.push(
      "Izmantota peļņa pēc nodokļiem, nevis pārskata gada peļņa pēc ārkārtas dividendēm un citiem koriģējumiem.",
    );
  return {
    kind,
    tone: delta > 0 ? "positive" : delta < 0 ? "negative" : "neutral",
    text,
    period: `${periodLabel(previous)} → ${periodLabel(current)}`,
    formula:
      rate === null
        ? `${label}: ${periodLabel(current)} − ${periodLabel(previous)}`
        : `${label}: (${periodLabel(current)} − ${periodLabel(previous)}) / ${periodLabel(previous)} × 100`,
    result: `${amount(now, c)} − ${amount(before, c)} = ${amount(delta, c, true)}${rate === null ? "" : `; ${amount(delta, c, true)} / ${amount(before, c)} × 100 = ${percent(rate, true)}`}`,
    inputs: [
      input(label, field, before, previous),
      input(label, field, now, current),
    ],
    notes,
    reports: [current, previous],
  };
}

/** What one rule found: a highlight, null when the rule does not apply, or
 * undefined when its inputs are missing. */
type RuleOutcome = Highlight | null | undefined;

/** Negative equity: a balance-sheet date fact. */
function negativeEquity(r: Financial): RuleOutcome {
  const { currency } = r;
  if (!finite(r.equity)) return undefined;
  if (r.equity >= 0) return null;
  return {
    kind: "negative_equity",
    tone: "negative",
    text: `Pašu kapitāls ir negatīvs: ${amount(r.equity, currency)}.`,
    period: date(r.period_end),
    formula: "Pašu kapitāls < 0",
    result: `${amount(r.equity, currency)} < 0`,
    inputs: [input(...LABEL.equity, r.equity, r)],
    notes: [],
    reports: [r],
  };
}

/** Losses after tax, counted back through contiguous comparable years. */
function losses(r: Financial, series: Financial[]): RuleOutcome {
  const { currency } = r;
  if (!finite(r.profit_after_tax)) return undefined;
  if (r.profit_after_tax >= 0) return null;
  const chain = [r];
  let stop = "";
  for (;;) {
    const before = previousComparable(chain.at(-1)!, series);
    if (!before) {
      stop =
        "Agrāka salīdzināma (blakus esoša, tāda paša veida un valūtas) pārskata nav.";
      break;
    }
    if (!finite(before.profit_after_tax)) {
      stop = `${periodLabel(before)}: peļņa pēc nodokļiem nav norādīta.`;
      break;
    }
    if (before.profit_after_tax >= 0) {
      stop = `${periodLabel(before)}: peļņa pēc nodokļiem ${amount(before.profit_after_tax, currency)}.`;
      break;
    }
    chain.push(before);
  }

  const n = chain.length;
  const first = chain.at(-1)!;
  return {
    kind: "losses",
    tone: "negative",
    text:
      n === 1
        ? `Peļņa pēc nodokļiem ir negatīva: ${amount(r.profit_after_tax, currency)}.`
        : `Peļņa pēc nodokļiem negatīva ${n} ${plural(n, "gadu", "gadus")} pēc kārtas; ${periodLabel(r)}: ${amount(r.profit_after_tax, currency)}.`,
    period:
      n === 1 ? periodLabel(r) : `${periodLabel(first)} – ${periodLabel(r)}`,
    formula:
      "Peļņa / zaudējumi pēc nodokļa < 0 katrā secīgā salīdzināmā periodā",
    result: chain
      .map((x) => `${periodLabel(x)}: ${amount(x.profit_after_tax!, currency)}`)
      .reverse()
      .join("; "),
    inputs: chain.map((x) => input(...LABEL.profit, x.profit_after_tax!, x)),
    notes: [
      stop,
      "Izmantota peļņa pēc nodokļiem, nevis pārskata gada peļņa pēc ārkārtas dividendēm un citiem koriģējumiem.",
    ],
    reports: chain,
  };
}

/** Working capital: only when both totals are reported. */
function workingCapitalDeficit(r: Financial): RuleOutcome {
  const { currency } = r;
  if (!finite(r.current_assets) || !finite(r.current_liabilities))
    return undefined;
  const gap = r.current_assets - r.current_liabilities;
  if (gap >= 0) return null;
  return {
    kind: "working_capital_deficit",
    tone: "negative",
    text: `Īstermiņa kreditori pārsniedz apgrozāmos līdzekļus par ${amount(-gap, currency)}.`,
    period: date(r.period_end),
    formula: "Apgrozāmie līdzekļi kopā − Īstermiņa kreditori",
    result: `${amount(r.current_assets, currency)} − ${amount(r.current_liabilities, currency)} = ${amount(gap, currency)}`,
    inputs: [
      input(...LABEL.currentAssets, r.current_assets, r),
      input(...LABEL.currentLiabilities, r.current_liabilities, r),
    ],
    notes: [],
    reports: [r],
  };
}

/** Cash relative to short-term liabilities; a ratio, not a threshold. */
function cashCoverage(r: Financial): RuleOutcome {
  const { currency } = r;
  if (
    !finite(r.cash) ||
    !finite(r.current_liabilities) ||
    r.cash < 0 ||
    r.current_liabilities <= 0
  )
    return undefined;
  const ratio = (r.cash / r.current_liabilities) * 100;
  // Very large shares read better as a multiple ("35,6 reizes").
  const multiple = ratio >= 200;
  return {
    kind: "cash_to_current_liabilities",
    tone: "neutral",
    text: multiple
      ? `Nauda ir ${number(ratio / 100, 1)} reizes lielāka par īstermiņa kreditoru summu: ${figure(r.cash)} pret ${amount(r.current_liabilities, currency)}.`
      : `Nauda ir ${percent(ratio)} no īstermiņa kreditoru summas: ${figure(r.cash)} pret ${amount(r.current_liabilities, currency)}.`,
    period: date(r.period_end),
    formula: multiple
      ? "Nauda / Īstermiņa kreditori"
      : "Nauda / Īstermiņa kreditori × 100",
    result: multiple
      ? `${amount(r.cash, currency)} / ${amount(r.current_liabilities, currency)} = ${number(ratio / 100, 1)}`
      : `${amount(r.cash, currency)} / ${amount(r.current_liabilities, currency)} × 100 = ${percent(ratio)}`,
    inputs: [
      input(...LABEL.cash, r.cash, r),
      input(...LABEL.currentLiabilities, r.current_liabilities, r),
    ],
    notes: [],
    reports: [r],
  };
}

/** Keeps the profit-measure qualification that the earlier summary showed. */
function extraordinaryDividends(r: Financial): Highlight | null {
  const { currency } = r;
  if (
    !finite(r.extraordinary_dividends) ||
    r.extraordinary_dividends <= 0 ||
    !finite(r.profit)
  )
    return null;
  return {
    kind: "extraordinary_dividends",
    tone: "neutral",
    text: `Pārskatā norādītas ārkārtas dividendes ${amount(r.extraordinary_dividends, currency)}; pārskata gada ${r.profit < 0 ? "zaudējumi" : "peļņa"} ir ${amount(r.profit, currency)}.`,
    period: periodLabel(r),
    formula:
      "Atsevišķi avota posteņi: ārkārtas dividendes un pārskata gada peļņa / zaudējumi",
    result: `${amount(r.extraordinary_dividends, currency)}; ${amount(r.profit, currency)}`,
    inputs: [
      input(...LABEL.dividends, r.extraordinary_dividends, r),
      input(...LABEL.netIncome, r.profit, r),
      ...(finite(r.profit_after_tax)
        ? [input(...LABEL.profit, r.profit_after_tax, r)]
        : []),
    ],
    notes: [
      "Peļņa pēc nodokļiem un pārskata gada rezultāts ir atsevišķi avota posteņi. Starp tiem var būt arī citi koriģējumi.",
    ],
    reports: [r],
  };
}

/**
 * Highlights for `selected`, using only reports of its kind and currency from
 * `reports` for period comparisons. Order is fixed: balance-sheet position,
 * losses, liquidity, then changes against the previous comparable period.
 */
export function financialHighlights(
  selected: Financial | undefined,
  reports: Financial[],
): HighlightResult {
  if (!selected) return { highlights: [], unavailable: [] };
  if (!usable(selected) || !scale(selected))
    return {
      highlights: [],
      unavailable: ["pārskata valūta, periods vai skaitļu mērogs"],
    };
  const highlights: Highlight[] = [];
  const unavailable: string[] = [];
  const check = (missing: string, outcome: RuleOutcome) => {
    if (outcome) highlights.push(outcome);
    else if (outcome === undefined) unavailable.push(missing);
  };
  const series = reports.filter(
    (r) =>
      reportKind(r.type) === reportKind(selected.type) &&
      r.currency === selected.currency,
  );

  check("pašu kapitāls", negativeEquity(selected));
  check("peļņa pēc nodokļiem", losses(selected, series));
  check(
    "apgrozāmo līdzekļu un īstermiņa kreditoru starpība",
    workingCapitalDeficit(selected),
  );
  check("naudas attiecība pret īstermiņa kreditoriem", cashCoverage(selected));
  const previous = previousComparable(selected, series);
  if (previous) {
    check("apgrozījuma izmaiņa", change("turnover_change", selected, previous));
    check(
      "peļņas pēc nodokļiem izmaiņa",
      change("profit_change", selected, previous),
    );
  } else unavailable.push("salīdzinājums ar iepriekšējo periodu");
  const dividends = extraordinaryDividends(selected);
  if (dividends) highlights.push(dividends);

  return { highlights, unavailable };
}
