import type { Financial, Profile } from "./types";
import type { ComparisonMetric } from "./comparison.ts";
import { vatStatus } from "./company-facts.ts";
import {
  comparisonConclusion,
  companyInsightName,
  financialInsights,
  type InsightSubject,
} from "./financial-insights.ts";
import { date, money, number } from "./format.ts";

/** Register facts two companies are compared by. */
export const pairFacts: [label: string, value: (profile: Profile) => string][] =
  [
    ["Reģistrēts", ({ company }) => date(company.registered_on)],
    ["Juridiskā forma", ({ company }) => company.legal_form || "—"],
    [
      "Darbības joma",
      ({ company }) => company.industry_label || company.industry || "—",
    ],
    ["Juridiskā adrese", ({ company }) => company.address || "—"],
    ["PVN statuss", ({ vat }) => (vat ? vatStatus(vat) : "Dati nav pieejami")],
    [
      "VID reitings",
      ({ rating }) =>
        rating ? `${rating.value} · ${rating.description}` : "—",
    ],
    ["Reitinga datums", ({ rating }) => date(rating?.date)],
  ];

/** What two annual reports are compared by. */
export const measureLabels: Record<ComparisonMetric, string> = {
  turnover: "Apgrozījums",
  profit_after_tax: "Peļņa pēc nodokļiem",
  profit: "Pārskata gada peļņa / zaudējumi",
  extraordinary_dividends: "Ārkārtas dividendes",
  assets: "Aktīvi",
  equity: "Pašu kapitāls",
  liabilities: "Saistības",
  current_assets: "Apgrozāmie līdzekļi",
  current_liabilities: "Īstermiņa saistības",
  cash: "Nauda",
  employees: "Darbinieki",
};

export const measureText = (
  key: ComparisonMetric,
  value: number | null,
  currency?: string,
) => (key === "employees" ? number(value) : money(value, currency));

/** The figure a report states, null when there is none. */
export function measureAmount(
  report: Financial | undefined,
  key: ComparisonMetric,
) {
  const value = report?.[key];
  return typeof value === "number" ? value : null;
}

export const isLoss = (key: ComparisonMetric, value: number | null) =>
  (key === "profit" || key === "profit_after_tax") && (value ?? 0) < 0;

const insightSubject = (
  profile: Profile,
  report?: Financial,
): InsightSubject => ({
  name: companyInsightName(profile.company),
  registrationNumber: profile.company.registration_number,
  reports: profile.financials,
  report,
});

/** What the two reports say together; null when nothing can be said. */
export function pairConclusion(
  left: Profile,
  right: Profile,
  leftReport?: Financial,
  rightReport?: Financial,
) {
  const subjects = [
    insightSubject(left, leftReport),
    insightSubject(right, rightReport),
  ] as const;
  const insights = financialInsights(...subjects);
  const conclusion = comparisonConclusion(...subjects);
  if (!insights.length && !conclusion) return null;
  return {
    insights,
    conclusion,
    /** Everything with a calculation behind it, the conclusion's first. */
    evidence: conclusion ? [conclusion.evidence, ...insights] : insights,
    /** One of the conclusion's figures as text. */
    figure: (value: number | null, unit: string) =>
      value === null
        ? "—"
        : unit === "percent"
          ? `${number(value, 1)}%`
          : money(value, leftReport?.currency),
  };
}

const samePeriod = (a: Financial, b: Financial) =>
  a.period_start &&
  a.period_end &&
  a.period_start === b.period_start &&
  a.period_end === b.period_end;

/** Why the two reports cannot be compared outright, if so. */
export function pairNotice(
  left: Financial | undefined,
  right: Financial | undefined,
  currency: string,
) {
  if (!left || !right)
    return `Izvēlētajā periodā nav abu uzņēmumu pārskatu ${currency} valūtā.`;
  return samePeriod(left, right)
    ? null
    : "Pārskatu periodi atšķiras vai nav norādīti; kopējs secinājums nav pieejams.";
}
