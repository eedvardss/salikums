import type { Financial } from "./types";
import { date } from "./format";
export function fullYear(report: Financial) {
  if (!report.period_start || !report.period_end) return false;
  const days =
    (Date.parse(report.period_end) - Date.parse(report.period_start)) /
    86400000;
  return days >= 350 && days <= 370;
}
export function periodCaption(report: Financial, reports: Financial[]) {
  return !fullYear(report) ||
    reports.filter((r) => r.year === report.year).length > 1
    ? `${date(report.period_start)}–${date(report.period_end)}`
    : null;
}
