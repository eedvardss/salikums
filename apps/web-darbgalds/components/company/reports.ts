import type { Financial } from "@shared/lib/types";
import { sortReports } from "@shared/lib/financial";
import { reportKind } from "@shared/lib/comparison";

/** Individual reports in the newest report's currency, newest first. */
export function individualReports(financials: Financial[]) {
  const reports = sortReports(
    financials.filter((report) => reportKind(report.type) === "individual"),
  );
  return reports.filter((report) => report.currency === reports[0].currency);
}
