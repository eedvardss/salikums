import type { ComparisonMetric } from "@shared/lib/comparison";
import { money, number } from "@shared/lib/format";

export type MeasureKey = ComparisonMetric;

/** What two annual reports are compared by. */
export const measures: { key: MeasureKey; label: string }[] = [
  { key: "turnover", label: "Apgrozījums" },
  { key: "profit_after_tax", label: "Peļņa pēc nodokļiem" },
  { key: "profit", label: "Pārskata gada peļņa / zaudējumi" },
  { key: "extraordinary_dividends", label: "Ārkārtas dividendes" },
  { key: "assets", label: "Aktīvi" },
  { key: "equity", label: "Pašu kapitāls" },
  { key: "liabilities", label: "Saistības" },
  { key: "current_assets", label: "Apgrozāmie līdzekļi" },
  { key: "current_liabilities", label: "Īstermiņa saistības" },
  { key: "cash", label: "Nauda" },
  { key: "employees", label: "Darbinieki" },
];

export const measureText = (
  key: MeasureKey,
  value: number | null,
  currency: string,
) => (key === "employees" ? number(value) : money(value, currency));
