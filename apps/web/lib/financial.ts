import type { Financial } from "./types";
import { date } from "./format";
export function fullYear(report: Financial) {
  if (!report.period_start || !report.period_end) return false;
  const days =
    (Date.parse(report.period_end) - Date.parse(report.period_start)) /
    86400000;
  return days >= 350 && days <= 370;
}
/** The report period is exactly its calendar year. */
export const coversCalendarYear = (report: Financial) =>
  report.period_start === `${report.year}-01-01` &&
  report.period_end === `${report.year}-12-31`;
/** An individual EUR calendar-year report (the peer-comparison basis). */
export const isCalendarYearEurReport = (report: Financial) =>
  ["UGP", "individual"].includes(report.type) &&
  report.currency === "EUR" &&
  coversCalendarYear(report);
export function periodCaption(report: Financial, reports: Financial[]) {
  return !fullYear(report) ||
    reports.filter((r) => r.year === report.year).length > 1
    ? `${date(report.period_start)}–${date(report.period_end)}`
    : null;
}
