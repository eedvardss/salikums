/** Company facts as short Latvian sentences. A missing figure gives no sentence. */
import type { Company, Financial } from "./types";
import { number, plural } from "./format.ts";

const monthsIn = [
  "janvārī",
  "februārī",
  "martā",
  "aprīlī",
  "maijā",
  "jūnijā",
  "jūlijā",
  "augustā",
  "septembrī",
  "oktobrī",
  "novembrī",
  "decembrī",
];

/** "1992. gada 13. janvārī"; null for a missing or partial date. */
export function onDate(value: string | null | undefined) {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value ?? "");
  const month = match && monthsIn[Number(match[2]) - 1];
  return month ? `${match[1]}. gada ${Number(match[3])}. ${month}` : null;
}

/** "1,2 mljrd. EUR", "40 milj. EUR", "350 tūkst. EUR". */
export function roundMoney(value: number, currency: string) {
  const size = Math.abs(value);
  const scaled =
    size >= 1e9
      ? `${number(value / 1e9, 2)} mljrd.`
      : size >= 1e6
        ? `${number(value / 1e6, 1)} milj.`
        : size >= 1e4
          ? `${number(value / 1e3)} tūkst.`
          : number(value);
  return `${scaled} ${currency}`;
}

export function statusSentence(company: Company) {
  const since = onDate(company.registered_on);
  if (company.status === "active")
    return since ? `Reģistrā aktīvs, reģistrēts ${since}.` : "Reģistrā aktīvs.";
  const until = onDate(company.terminated_on ?? company.closed_on);
  return until
    ? `Reģistrā vairs nav aktīvs, darbība izbeigta ${until}.`
    : "Reģistrā nav aktīvs.";
}

/** ", par 7% vairāk nekā gadu iepriekš"; empty when the years cannot be compared. */
function comparedWithYearBefore(now: number, before: number | null) {
  if (before == null || before <= 0 || now < 0) return "";
  const change = ((now - before) / before) * 100;
  if (Math.abs(change) < 0.05) return ", tikpat, cik gadu iepriekš";
  return `, par ${number(Math.abs(change), 1)}% ${change > 0 ? "vairāk" : "mazāk"} nekā gadu iepriekš`;
}

export function turnoverSentence(report?: Financial, previous?: Financial) {
  if (report?.turnover == null) return null;
  const { turnover, currency, year } = report;
  return `${year}. gadā apgrozījums bija ${roundMoney(turnover, currency)}${comparedWithYearBefore(turnover, previous?.turnover ?? null)}.`;
}

export function profitSentence(report?: Financial) {
  const profit = report?.profit_after_tax;
  if (report == null || profit == null) return null;
  if (profit === 0) return "Pēc nodokļiem nebija ne peļņas, ne zaudējumu.";
  const amount = roundMoney(Math.abs(profit), report.currency);
  return profit < 0
    ? `Zaudējumi pēc nodokļiem: ${amount}.`
    : `Peļņa pēc nodokļiem: ${amount}.`;
}

export function staffSentence(report?: Financial) {
  const staff = report?.employees;
  if (staff == null) return null;
  if (staff === 0) return "Darbinieku nebija.";
  return `Vidēji gadā strādāja ${number(staff)} ${plural(staff, "darbinieks", "darbinieki")}.`;
}
