import type { ComparisonMetric } from "@shared/lib/comparison";

/** What two annual reports are compared by, in reading order. */
export const measures: ComparisonMetric[] = [
  "turnover",
  "profit_after_tax",
  "profit",
  "extraordinary_dividends",
  "assets",
  "equity",
  "liabilities",
  "current_assets",
  "current_liabilities",
  "cash",
  "employees",
];
