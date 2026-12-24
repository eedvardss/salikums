import { useState } from "react";
import type { Financial } from "@shared/lib/types";
import { comparisonYears, reportKind } from "@shared/lib/comparison";
import { latestComparable, selectReport } from "@shared/lib/financial-insights";

/**
 * The currency and year two companies are compared in, and their reports for
 * them. Starts at the latest year with matching periods; a choice that no longer
 * exists after another choice falls back to the default.
 */
export function useComparableReports(
  left: Financial[],
  right: Financial[],
  kind: string,
) {
  const currencies = [
    ...new Set(
      [...left, ...right]
        .filter((r) => reportKind(r.type) === kind)
        .map((r) => r.currency)
        .filter((c) => c !== "UNKNOWN"),
    ),
  ];
  const [selectedCurrency, setCurrency] = useState(
    currencies.includes("EUR") ? "EUR" : currencies[0] || "UNKNOWN",
  );
  const currency = currencies.includes(selectedCurrency)
    ? selectedCurrency
    : currencies[0] || "UNKNOWN";
  const inCurrency = (reports: Financial[]) =>
    reports.filter((r) => r.currency === currency);
  const leftReports = inCurrency(left);
  const rightReports = inCurrency(right);

  const years = comparisonYears(leftReports, rightReports, kind);
  const [selectedYear, setYear] = useState<number | undefined>(undefined);
  const preferredYear =
    latestComparable(leftReports, rightReports, kind, currency)?.[0].year ??
    years.preferred;
  const year =
    selectedYear !== undefined && years.all.includes(selectedYear)
      ? selectedYear
      : preferredYear;
  const reportOf = (reports: Financial[]) =>
    year === undefined ? undefined : selectReport(reports, kind, year);

  return {
    currencies,
    currency,
    chooseCurrency: (next: string) => {
      setCurrency(next);
      setYear(undefined);
    },
    years: years.all,
    year,
    chooseYear: setYear,
    leftReport: reportOf(leftReports),
    rightReport: reportOf(rightReports),
  };
}
