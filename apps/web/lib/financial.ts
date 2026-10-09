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

const statementNames: Record<string, string> = {
  balance: "Bilance",
  income: "Peļņas vai zaudējumu aprēķins",
  cash_flow: "Naudas plūsmas pārskats",
  metadata: "Gada pārskata vispārīgā informācija",
};

/** The annual-report part a source field comes from, in plain Latvian. */
export const statementName = (field: string) =>
  statementNames[field.split(".")[0]] ?? "Gada pārskats";
