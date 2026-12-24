import { useMemo, useState } from "react";
import type { Financial } from "@shared/lib/types";
import { previousYearReport, sortReports } from "@shared/lib/financial";

/**
 * Which annual reports the finance section shows: report type (individual first),
 * currency and year, plus the comparable report a year earlier.
 * Changing the type or currency goes back to the newest year.
 */
export function useReportSelection(financials: Financial[]) {
  const types = [...new Set(financials.map((r) => r.type))];
  const [type, setType] = useState(
    types.find((t) => t === "UGP" || t === "individual") || types[0] || "",
  );
  const reports = useMemo(
    () => sortReports(financials.filter((r) => r.type === type)),
    [financials, type],
  );
  const currencies = [...new Set(reports.map((r) => r.currency))];
  const [chosenCurrency, setCurrency] = useState(reports[0]?.currency || "EUR");
  const currency = currencies.includes(chosenCurrency)
    ? chosenCurrency
    : currencies[0];
  const series = reports.filter((r) => r.currency === currency);
  const [yearId, setYearId] = useState(series[0]?.id || "");
  const selected = series.find((r) => r.id === yearId) || series[0];
  return {
    types,
    type,
    chooseType: (value: string) => {
      setType(value);
      setYearId("");
    },
    /** Every report of the chosen type, newest first, in all currencies. */
    reports,
    currencies,
    currency,
    chooseCurrency: (value: string) => {
      setCurrency(value);
      setYearId("");
    },
    /** The chosen type's reports in the chosen currency, newest first. */
    series,
    selected,
    previous: previousYearReport(selected, series),
    chooseYear: setYearId,
  };
}

export type ReportSelection = ReturnType<typeof useReportSelection>;
