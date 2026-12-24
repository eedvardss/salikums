import { number } from "./format.ts";

/** The tax year's employee-side rules behind the net estimate. */
export type WageNetRules = {
  employee_insurance_rate: number;
  contribution_ceiling_eur: number;
  non_taxable_minimum_eur: number;
  income_tax_brackets: { up_to_eur: number | null; rate: number }[];
  /** Employers applied a lower, income-dependent minimum to higher pay that year. */
  differentiated_minimum_applied: boolean;
  assumptions: string[];
  source_url: string;
};

export type WagePoint = {
  period: string;
  period_kind: "quarter" | "annual";
  year: number;
  quarter: number | null;
  period_start: string;
  period_end: string;
  months: 3 | 12;
  estimated_monthly_gross_eur: number | null;
  /** Approximate net of the same estimate; null without an estimate. */
  estimated_monthly_net_eur?: number | null;
  net_rules?: WageNetRules | null;
  status:
    | "estimated"
    | "small_group"
    | "invalid_employees"
    | "missing_contributions"
    | "negative_contributions"
    | "zero_contributions"
    | "imprecise_contributions"
    | "unsupported_year"
    | "conflicting_records";
  employees: number | null;
  /** Headcount below which the estimate is hidden (ATLAS_WAGE_MIN_EMPLOYEES). */
  minimum_employees?: number;
  social_insurance_paid_eur: number | null;
  standard_contribution_rate: number | null;
  change_from: string | null;
  change_amount_eur: number | null;
  change_percent: number | null;
  source: string;
  source_url: string;
  method_source_url?: string;
  source_observed_at: string | null;
  snapshot_at: string;
  method: "vid_vsaoi_standard_rate";
};

export type Wages = {
  latest: WagePoint | null;
  history: WagePoint[];
  invalid_period_records?: number;
};

// A report-year selection must never fall back to another year's VID figure.
// Prefer an annual estimate; otherwise use the latest reported quarter in that
// year, retaining its status rather than skipping a suppressed/missing value.
export function wageForYear(
  wages: Wages,
  year?: number,
  kind?: WagePoint["period_kind"],
): WagePoint | null {
  if (year == null) return wages.latest;
  const points = [
    ...wages.history,
    ...(wages.latest ? [wages.latest] : []),
  ].filter(
    (point) => point.year === year && (!kind || point.period_kind === kind),
  );
  return (
    points.find((point) => point.period_kind === "annual") ||
    points.sort((a, b) => (b.quarter || 0) - (a.quarter || 0))[0] ||
    null
  );
}

export function wagePeriod(period: string): string {
  const quarter = /^(\d{4})-Q([1-4])$/.exec(period);
  return quarter
    ? `${quarter[1]}. ${quarter[2]}. cet.`
    : /^\d{4}$/.test(period)
      ? `${period}. gads`
      : period;
}

export function wageValue(point: WagePoint | null | undefined): string {
  return point?.status === "estimated" &&
    point.estimated_monthly_gross_eur != null
    ? `≈ ${number(point.estimated_monthly_gross_eur)} €/mēn.`
    : "—";
}

/** "≈ 1 091 €/mēn." for the approximate net, or an em dash. */
export function wageNetValue(point: WagePoint | null | undefined): string {
  return point?.status === "estimated" &&
    point.estimated_monthly_net_eur != null
    ? `≈ ${number(point.estimated_monthly_net_eur)} €/mēn.`
    : "—";
}

const percent = (rate: number) => `${number(rate * 100, 1)}%`;

/** The point's year rules in plain language, one line each ("Kā aprēķināts"). */
export function wageNetRuleLines(rules: WageNetRules): string[] {
  const brackets = rules.income_tax_brackets
    .map((bracket, index, all) => {
      const from = index ? all[index - 1].up_to_eur : null;
      const range =
        bracket.up_to_eur == null
          ? `virs ${number(from)} €`
          : from == null
            ? `līdz ${number(bracket.up_to_eur)} €`
            : `${number(from)}–${number(bracket.up_to_eur)} €`;
      return `${percent(bracket.rate)} ${range}`;
    })
    .join(", ");
  return [
    `Darbinieka sociālās iemaksas ${percent(rules.employee_insurance_rate)} (līdz ${number(rules.contribution_ceiling_eur)} € gadā).`,
    `Neapliekamais minimums ${number(rules.non_taxable_minimum_eur)} € mēnesī.`,
    `Iedzīvotāju ienākuma nodoklis gada apliekamajam ienākumam: ${brackets}.`,
  ];
}

export function wageChange(point: WagePoint | null | undefined): string {
  if (point?.status !== "estimated" || !point.change_from) return "";
  if (point.change_percent != null) {
    const rounded =
      (Math.sign(point.change_percent) *
        Math.round(Math.abs(point.change_percent) * 10)) /
      10;
    return `${rounded > 0 ? "+" : ""}${number(rounded || 0, 1)}%`;
  }
  if (point.change_amount_eur != null) return wageChangeAmount(point);
  return "";
}

export function wageChangeAmount(point: WagePoint | null | undefined): string {
  if (
    point?.status !== "estimated" ||
    !point.change_from ||
    point.change_amount_eur == null
  )
    return "";
  const rounded =
    Math.sign(point.change_amount_eur) *
    Math.round(Math.abs(point.change_amount_eur));
  return `${rounded > 0 ? "+" : ""}${number(rounded || 0)} €`;
}

/** The change as amount and percent, "+120 € · +8%"; empty without an estimate. */
export function wageChangeText(point: WagePoint | null): string {
  if (!point || point.status !== "estimated") return "";
  const amount = wageChangeAmount(point);
  const percent = point.change_percent == null ? "" : wageChange(point);
  return [amount, percent].filter(Boolean).join(" · ");
}

/** "Pret 2025. 1. cet.: +35 EUR/mēn. (+2,1%)"; empty without an earlier period. */
export function wageChangeTitle(point: WagePoint | null): string {
  if (!point?.change_from) return "";
  const { change_amount_eur: amount, change_percent } = point;
  const amountText =
    amount != null ? `${amount > 0 ? "+" : ""}${number(amount)} EUR/mēn.` : "";
  const percentText = change_percent != null ? ` (${wageChange(point)})` : "";
  return `Pret ${wagePeriod(point.change_from)}: ${amountText}${percentText}`;
}

/** Smallest headcount for which an estimate is shown; 3 unless the operator raised it. */
export const minimumEmployees = (point: WagePoint) =>
  point.minimum_employees ?? 3;

export function wageUnavailable(point: WagePoint | null | undefined): string {
  if (!point) return "VID dati nav pieejami.";
  const reasons: Record<WagePoint["status"], string> = {
    estimated: "",
    small_group: `Aplēse paslēpta: mazāk par ${minimumEmployees(point)} darbiniekiem.`,
    invalid_employees: "Nav derīga VID vidējā darbinieku skaita.",
    missing_contributions: "Nav publicēta sociālo iemaksu summa.",
    negative_contributions: "Negatīvas sociālās iemaksas; aplēse nav pieejama.",
    zero_contributions:
      "Periodā samaksātas 0 € sociālās iemaksas; tā nav alga, aplēse nav pieejama.",
    imprecise_contributions:
      "VID sociālās iemaksas noapaļo līdz 10 €; tik mazai summai aplēse būtu neprecīza.",
    unsupported_year: "Šim periodam nav pārbaudītas aprēķina likmes.",
    conflicting_records: "Avotā ir savstarpēji atšķirīgi ieraksti.",
  };
  return reasons[point.status];
}

/** The short form of `wageUnavailable`, for places with no room for the reason. */
export function wageUnavailableLabel(point: WagePoint | null): string {
  if (point?.status === "small_group")
    return `Mazāk par ${minimumEmployees(point)} darbiniekiem`;
  return point ? "Aplēse nav pieejama" : "VID dati nav pieejami";
}

export type WageChartPoint = {
  period: string;
  label: string;
  value: number | null;
  point: WagePoint | null;
};

// Empty calendar slots stop the chart from joining across unpublished periods.
export function wageChartPoints(
  history: WagePoint[],
  kind: WagePoint["period_kind"],
): WageChartPoint[] {
  const rows = history
    .filter((point) => point.period_kind === kind)
    .map((point) => {
      const match = /^(\d{4})(?:-Q([1-4]))?$/.exec(point.period);
      if (!match || (kind === "quarter") !== Boolean(match[2])) return null;
      return {
        point,
        slot:
          kind === "quarter"
            ? Number(match[1]) * 4 + Number(match[2]) - 1
            : Number(match[1]),
      };
    })
    .filter((row): row is { point: WagePoint; slot: number } => row !== null)
    .sort((a, b) => a.slot - b.slot);
  if (!rows.length) return [];
  const bySlot = new Map(rows.map((row) => [row.slot, row.point]));
  const result: WageChartPoint[] = [];
  for (let slot = rows[0].slot; slot <= rows.at(-1)!.slot; slot++) {
    const year = kind === "quarter" ? Math.floor(slot / 4) : slot;
    const quarter = (slot % 4) + 1;
    const period = kind === "quarter" ? `${year}-Q${quarter}` : String(year);
    const point = bySlot.get(slot) || null;
    result.push({
      period,
      label: kind === "quarter" ? `${year} Q${quarter}` : String(year),
      value:
        point?.status === "estimated"
          ? point.estimated_monthly_gross_eur
          : null,
      point,
    });
  }
  return result;
}
