import type { PlaceAnalysis } from "./place-analysis";
import {
  GROUP_ORDER,
  type Check,
  type summariseCompanies,
} from "./place-signals";

const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 0 });
const compactNumber = new Intl.NumberFormat("lv-LV", {
  notation: "compact",
  maximumFractionDigits: 1,
});

export type CompanySummary = ReturnType<typeof summariseCompanies>;
type KeyFact = { label: string; value: string; hint?: string };

/** The parcel, building and energy class at the point. */
export function propertyKeyFacts(analysis: PlaceAnalysis | null): KeyFact[] {
  if (!analysis) return [];
  const { parcel, building, energy } = analysis;
  const facts: KeyFact[] = [];
  if (parcel?.area)
    facts.push({
      label: "Zemes vienība",
      value: `${number.format(parcel.area)} m²`,
      hint: parcel.reference,
    });
  const buildingFact = (label: string) =>
    building?.facts.find((fact) => fact.label === label)?.value;
  const year = buildingFact("Būvniecības gads");
  const floors = buildingFact("Virszemes stāvi");
  if (year !== undefined || floors !== undefined)
    facts.push({
      label: "Ēka",
      value: [year, floors === undefined ? "" : `${floors} st.`]
        .filter(Boolean)
        .join(" · "),
      hint: buildingFact("Lietojums"),
    });
  if (energy)
    facts.push({
      label: "Energoklase",
      value: energy.class,
      hint: energy.valid ? "sertifikāts spēkā" : "sertifikāts nav spēkā",
    });
  return facts;
}

/** Employees and turnover of the companies registered at the address. */
export function companyKeyFacts(companies: CompanySummary | null): KeyFact[] {
  if (!companies || companies.total <= 0) return [];
  const atLeast = companies.complete ? "" : "≥ ";
  const facts: KeyFact[] = [];
  if (companies.employees != null)
    facts.push({
      label: "Darbinieki adresē",
      value: `${atLeast}${number.format(companies.employees)}`,
      hint: "aktīvie, pēc pārskatiem",
    });
  if (companies.turnover != null)
    facts.push({
      label: "Apgrozījums adresē",
      value: `${atLeast}${compactNumber.format(companies.turnover)} €`,
      hint: "aktīvie, pēc pārskatiem",
    });
  return facts;
}

/** The checks behind the signals, and the other checks that found something by group. */
export function arrangeChecks(analysis: PlaceAnalysis | null) {
  const checks: Check[] = analysis?.checks ?? [];
  const signals = (analysis?.signals ?? []).flatMap((signal) => {
    const check = checks.find(({ id }) => id === signal.checkId);
    return check ? [{ signal, check }] : [];
  });
  const shown = new Set(signals.map(({ check }) => check.id));
  const groups = GROUP_ORDER.map((group) => ({
    group,
    found: checks.filter(
      (check) =>
        check.group === group &&
        check.status === "found" &&
        !shown.has(check.id),
    ),
  })).filter(({ found }) => found.length > 0);
  return { signals, groups };
}
