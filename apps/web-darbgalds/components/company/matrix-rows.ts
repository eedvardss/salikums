import type { Financial } from "@shared/lib/types";
import { amountUnit, type AmountUnit } from "@shared/lib/amount-unit";
import { number } from "@shared/lib/format";
import {
  wageForYear,
  wagePeriod,
  wageUnavailable,
  wageUnavailableLabel,
  wageValue,
  type WagePoint,
  type Wages,
} from "@shared/lib/wages";
import {
  metrics,
  type Metric,
} from "@shared/components/company-profile/finance-metrics";

export type MatrixMetric = Metric | "wages";

export type MatrixRow = {
  key: MatrixMetric;
  label: string;
  /** Set small after the label: the unit when it is not the table's. */
  unit?: string;
  /** Why the chosen year has no figure. */
  note?: string;
  value: (report: Financial) => number | null;
  /** The figure as printed in the cell. */
  text: (value: number | null, amounts: AmountUnit) => string;
  /** The exact figure with its period and source. */
  title: (report: Financial) => string;
};

const whole = (value: number | null) => number(value);

/** The figures every report states. */
export const reportRows: MatrixRow[] = metrics.map(([key, label]) => {
  const people = key === "employees";
  return {
    key,
    label,
    unit: people ? "skaits" : undefined,
    value: (report) => report[key],
    text: people ? whole : (value, amounts) => amounts.text(value),
    title: (report) =>
      `${label}, ${report.year}: ${number(report[key])}${people || report[key] == null ? "" : ` ${report.currency}`}`,
  };
});

const wageNote = (point: WagePoint | null) =>
  point?.status === "estimated" ? undefined : wageUnavailableLabel(point);

/** VID's estimate of the same year; a year without one says why. */
const wageRow = (wages: Wages, year: number): MatrixRow => ({
  key: "wages",
  label: "Bruto alga, aplēse",
  unit: "€/mēn.",
  note: wageNote(wageForYear(wages, year)),
  value: ({ year }) => {
    const point = wageForYear(wages, year);
    return point?.status === "estimated"
      ? point.estimated_monthly_gross_eur
      : null;
  },
  text: whole,
  title: ({ year }) => {
    const point = wageForYear(wages, year);
    return point?.status === "estimated"
      ? `${wagePeriod(point.period)}: ${wageValue(point)}`
      : wageUnavailable(point);
  },
});

/** With the wage estimate, or why the chosen year has none. */
export const matrixRowsWithWages = (wages: Wages, year: number) => [
  ...reportRows,
  wageRow(wages, year),
];

/** The unit that fits every amount these reports state. */
export const reportsAmountUnit = (reports: Financial[]) =>
  amountUnit(
    metrics.flatMap(([key]) =>
      key === "employees" ? [] : reports.map((report) => report[key]),
    ),
  );

export type YearChange = {
  label: string;
  /** Null when a percentage would mislead: no earlier figure, or a loss. */
  of: (row: MatrixRow) => { text: string; down: boolean } | null;
};

/** The chosen year against the comparable one before it. */
export function yearChange(
  report: Financial,
  previous?: Financial,
): YearChange | undefined {
  if (!previous) return undefined;
  return {
    label: `Pret ${previous.year}`,
    of(row) {
      const now = row.value(report);
      const before = row.value(previous);
      const count = row.key === "employees";
      if (now == null || before == null) return null;
      if (!count && (before <= 0 || now < 0)) return null;
      const change = count ? now - before : ((now - before) / before) * 100;
      return {
        text: `${change > 0 ? "+" : ""}${number(change, 1)}${count ? "" : "%"}`,
        down: change < 0,
      };
    },
  };
}
