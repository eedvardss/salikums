/**
 * Altman Z″ (1983/1995 variant for non-manufacturing and private firms):
 *   Z″ = 6,56·X1 + 3,26·X2 + 6,72·X3 + 1,05·X4
 * a statistical indicator from one annual report, not a credit rating.
 *
 * Every input must exist; a missing value is unknown, never zero. UR open data
 * has no retained-earnings line, so X2 uses equity minus the registered paid-up
 * capital as stated by the Commercial Register. That capital is a single
 * current record, so it is used only for a balance date on or after the
 * record's `date_from` (the capital cannot have changed since). EBIT is profit
 * before tax plus interest expenses. Nothing is shown for banks and insurers
 * (NACE section K), consolidated reports, non-EUR or part-year periods, or
 * companies with fewer than two individual-report years.
 *
 * The model was calibrated on US firms; it is not validated on Latvian
 * companies (docs/TODO.md, "Validate financial indicators/models").
 */
import type { Financial } from "./types";
import { reportKind } from "./comparison.ts";
import { annual, finite, scale, signedNumber } from "./financial-highlights.ts";
import { date } from "./format.ts";

export const ALTMAN_VERSION = 1;
/**
 * UR open data has no retained-earnings line, so X2 uses a disclosed proxy.
 * Set to false to show no Z″ until genuine retained earnings are available.
 */
export const RETAINED_EARNINGS_PROXY = true;
export const WEIGHTS = { x1: 6.56, x2: 3.26, x3: 6.72, x4: 1.05 } as const;
/** Zone limits of the model: above SAFE, between GREY and SAFE, below GREY. */
export const SAFE = 2.6;
export const GREY = 1.1;

export type Zone = "safe" | "grey" | "distress";
export const zoneLabels: Record<Zone, string> = {
  safe: "Drošā zona",
  grey: "Pelēkā zona",
  distress: "Grūtību zona",
};

export type CapitalRow = {
  amount?: unknown;
  currency?: unknown;
  date_from?: unknown;
  equity_capital_type?: unknown;
};

export type AltmanInput = {
  label: string;
  /** Source field such as `balance.equity`; `register.equity_capital` for UR. */
  field: string;
  value: number;
  /** Date or period the value refers to. */
  period: string;
  /** Overrides the annual-report part name for register-sourced inputs. */
  origin?: string;
};

export type AltmanTerm = {
  key: keyof typeof WEIGHTS;
  name: string;
  expression: string;
  ratio: number;
  weight: number;
  contribution: number;
  inputs: AltmanInput[];
};

export type Altman = {
  score: number;
  zone: Zone;
  report: Financial;
  terms: AltmanTerm[];
  /** The proxy and definitions used in place of source lines UR does not publish. */
  notes: string[];
};

/** NACE section K (financial and insurance activities) is divisions 64–66. */
export function isFinancialIndustry(industry: string | null | undefined) {
  const division = Number(String(industry || "").slice(0, 2));
  return division >= 64 && division <= 66;
}

export const zoneOf = (score: number): Zone =>
  score > SAFE ? "safe" : score >= GREY ? "grey" : "distress";

/** The single paid-up EUR capital record, or null when it is missing or ambiguous. */
export function paidUpCapital(rows: readonly CapitalRow[] | undefined) {
  if (!rows || rows.length !== 1) return null;
  const [row] = rows;
  const amount = Number(row.amount);
  const from = String(row.date_from || "").slice(0, 10);
  return row.equity_capital_type === "PAID_UP_EQUITY" &&
    row.currency === "EUR" &&
    row.amount != null &&
    Number.isFinite(amount) &&
    /^\d{4}-\d{2}-\d{2}$/.test(from)
    ? { amount, from }
    : null;
}

const income = (r: Financial, key: string) => {
  const factor = scale(r);
  const value = r.raw?.income?.[key];
  return factor && typeof value === "number" && Number.isFinite(value)
    ? value * factor
    : null;
};
const totalEquities = (r: Financial) => {
  const factor = scale(r);
  const value = r.raw?.balance?.total_equities;
  return factor && typeof value === "number" && Number.isFinite(value)
    ? value * factor
    : null;
};

/**
 * Z″ for `selected`, or null when it must not be shown. `reports` are all of
 * the company's reports, used only to count the years of individual reports.
 */
export function altmanZ(
  selected: Financial | undefined,
  reports: readonly Financial[],
  industry: string | null | undefined,
  capitalRows: readonly CapitalRow[] | undefined,
): Altman | null {
  const r = selected;
  if (!RETAINED_EARNINGS_PROXY || !r || reportKind(r.type) !== "individual")
    return null;
  // Unknown industry cannot rule out a bank or insurer.
  if (!industry || isFinancialIndustry(industry)) return null;
  const years = new Set(
    reports
      .filter((x) => reportKind(x.type) === "individual")
      .map((x) => x.year),
  );
  if (years.size < 2) return null;
  if (r.currency !== "EUR" || !annual(r)) return null;
  const capital = paidUpCapital(capitalRows);
  if (!capital || capital.from > r.period_end!) return null;
  const ebt = income(r, "income_before_income_taxes"),
    interest = income(r, "interest_expenses"),
    equities = totalEquities(r);
  const { assets, equity } = r;
  if (
    !finite(assets) ||
    assets <= 0 ||
    !finite(equity) ||
    !finite(r.current_assets) ||
    !finite(r.current_liabilities) ||
    !finite(ebt) ||
    !finite(interest) ||
    !finite(equities)
  )
    return null;
  const liabilities = equities - equity;
  if (liabilities <= 0) return null;

  const balanceDate = date(r.period_end);
  const year = String(r.year);
  const balance = (
    label: string,
    field: string,
    value: number,
  ): AltmanInput => ({
    label,
    field,
    value,
    period: balanceDate,
  });
  const totalAssets = balance("Aktīvi kopā", "balance.total_assets", assets);
  const ownEquity = balance("Pašu kapitāls", "balance.equity", equity);
  const x = {
    x1: (r.current_assets - r.current_liabilities) / assets,
    x2: (equity - capital.amount) / assets,
    x3: (ebt + interest) / assets,
    x4: equity / liabilities,
  };
  const make = (
    key: keyof typeof WEIGHTS,
    name: string,
    expression: string,
    inputs: AltmanInput[],
  ): AltmanTerm => ({
    key,
    name,
    expression,
    ratio: x[key],
    weight: WEIGHTS[key],
    contribution: WEIGHTS[key] * x[key],
    inputs,
  });
  const terms = [
    make(
      "x1",
      "Apgrozāmo līdzekļu pārpalikums pret aktīviem",
      "(Apgrozāmie līdzekļi kopā − Īstermiņa kreditori) / Aktīvi kopā",
      [
        balance(
          "Apgrozāmie līdzekļi kopā",
          "balance.total_current_assets",
          r.current_assets,
        ),
        balance(
          "Īstermiņa kreditori",
          "balance.current_liabilities",
          r.current_liabilities,
        ),
        totalAssets,
      ],
    ),
    make(
      "x2",
      "Uzkrātais kapitāls pret aktīviem",
      "(Pašu kapitāls − Apmaksātais pamatkapitāls) / Aktīvi kopā",
      [
        ownEquity,
        {
          label: "Apmaksātais pamatkapitāls",
          field: "register.equity_capital",
          value: capital.amount,
          period: `spēkā kopš ${date(capital.from)}`,
          origin: "Uzņēmumu reģistrs, pamatkapitāla ieraksts",
        },
        totalAssets,
      ],
    ),
    make(
      "x3",
      "Peļņa pirms procentiem un nodokļiem pret aktīviem",
      "(Peļņa pirms nodokļiem + Procentu izmaksas) / Aktīvi kopā",
      [
        {
          label: "Peļņa vai zaudējumi pirms nodokļiem",
          field: "income.income_before_income_taxes",
          value: ebt,
          period: year,
        },
        {
          label: "Procentu maksājumi un tamlīdzīgas izmaksas",
          field: "income.interest_expenses",
          value: interest,
          period: year,
        },
        totalAssets,
      ],
    ),
    make(
      "x4",
      "Pašu kapitāls pret saistībām",
      "Pašu kapitāls / (Pasīvi kopā − Pašu kapitāls)",
      [ownEquity, balance("Pasīvi kopā", "balance.total_equities", equities)],
    ),
  ];
  const score = terms.reduce((sum, t) => sum + t.contribution, 0);
  return {
    score,
    zone: zoneOf(score),
    report: r,
    terms,
    notes: [
      "UR atvērtajos datos nav nesadalītās peļņas posteņa. Tā vietā izmantots pašu kapitāls bez apmaksātā pamatkapitāla; tas ietver arī rezerves un citus pašu kapitāla elementus.",
      "Peļņa pirms procentiem un nodokļiem aprēķināta kā peļņa pirms nodokļiem plus procentu izmaksas. Saistības ir pasīvi kopā mīnus pašu kapitāls.",
    ],
  };
}

export const scoreText = (score: number) => signedNumber(score, 2);
export const ratioText = (ratio: number) => signedNumber(ratio, 4);
