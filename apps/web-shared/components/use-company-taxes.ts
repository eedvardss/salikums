import { useState } from "react";
import type { Profile } from "../lib/types";
import { quarterlyTaxes } from "../lib/supplemental";
import { annualTaxes, taxColumns, type TaxRow } from "../lib/taxes";

type Period = "annual" | "quarterly";

const periods: { value: Period; label: string }[] = [
  { value: "annual", label: "Pa gadiem" },
  { value: "quarterly", label: "Pa ceturkšņiem" },
];

/** Taxes by year or by quarter, starting with the years when there are any. */
export function useCompanyTaxes(
  taxes: Profile["taxes"],
  quarterly?: Profile["sections"][number],
) {
  const [period, setPeriod] = useState<Period>(
    taxes.length ? "annual" : "quarterly",
  );
  const annual = annualTaxes(taxes);
  const quarters: TaxRow[] = quarterlyTaxes(quarterly?.rows || []);
  const rows = period === "annual" ? annual : quarters;
  return {
    period,
    choosePeriod: setPeriod,
    /** Empty when only one of the two is published. */
    periods: annual.length > 0 && quarters.length > 0 ? periods : [],
    periodLabel: period === "annual" ? "Gads" : "Ceturksnis",
    rows,
    columns: taxColumns(rows),
  };
}
