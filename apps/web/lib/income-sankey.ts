/** Published P&L components only. Subtotals are validation targets, never flows. */
export type Flow = {
  key: string;
  label: string;
  value: number;
  kind: "income" | "expense" | "profit" | "loss" | "tax" | "rounding";
};
type Report = { raw: Record<string, Record<string, unknown>> };
export type IncomeFlow = {
  inputs: Flow[];
  outputs: Flow[];
  total: number;
  profit: number;
  rounding: number;
};
const common: [string, string, number][] = [
  ["net_turnover", "Apgrozījums", 1],
  ["other_operating_expenses", "Pārējās darbības izmaksas", -1],
  ["equity_investment_earnings", "Ieņēmumi no līdzdalības", 1],
  ["other_long_term_investment_earnings", "Ieguldījumu ieņēmumi", 1],
  ["other_interest_revenues", "Procentu ieņēmumi", 1],
  ["investment_fair_value_adjustments", "Ieguldījumu vērtības korekcijas", -1],
  ["interest_expenses", "Procentu izmaksas", -1],
  ["extra_revenues", "Ārkārtas ieņēmumi", 1],
  ["extra_expenses", "Ārkārtas izmaksas", -1],
  ["provision_for_income_taxes", "Uzņēmumu ienākuma nodoklis", -1],
];
const functional: [string, string, number][] = [
  ["by_function_cost_of_goods_sold", "Preču un pakalpojumu pašizmaksa", -1],
  ["by_function_selling_expenses", "Pārdošanas izmaksas", -1],
  ["by_function_administrative_expenses", "Administrācijas izmaksas", -1],
  ["by_function_other_operating_revenues", "Pārējie darbības ieņēmumi", 1],
];
const nature: [string, string, number][] = [
  ["by_nature_inventory_change", "Krājumu izmaiņas", 1],
  ["by_nature_long_term_investment_expenses", "Kapitalizētās izmaksas", 1],
  ["by_nature_other_operating_revenues", "Pārējie darbības ieņēmumi", 1],
  ["by_nature_material_expenses", "Materiālu izmaksas", -1],
  ["by_nature_labour_expenses", "Personāla izmaksas", -1],
  ["by_nature_depreciation_expenses", "Nolietojums", -1],
];
const finite = (v: unknown): v is number =>
  typeof v === "number" && Number.isFinite(v);
export function incomeSankey(report: Report): IncomeFlow | null {
  const raw = report.raw?.income;
  const unit = report.raw?.metadata?.rounded_to_nearest;
  const scale = unit === "ONES" ? 1 : unit === "THOUSANDS" ? 1000 : null;
  if (
    !raw ||
    !scale ||
    !finite(raw.net_turnover) ||
    !finite(raw.income_after_income_taxes)
  )
    return null;
  const hasFunction = functional.some(([key]) => finite(raw[key]));
  const hasNature = nature.some(([key]) => finite(raw[key]));
  // Ambiguous expense formats cannot be safely added together.
  if (hasFunction === hasNature) return null;
  const fields = [...common, ...(hasFunction ? functional : nature)];
  const inputs: Flow[] = [],
    outputs: Flow[] = [];
  let sum = 0,
    count = 0;
  for (const [key, label, sign] of fields) {
    const n = raw[key];
    if (!finite(n)) continue;
    count++;
    const signed = n * sign * scale;
    sum += signed;
    if (!signed) continue;
    const inverse = n < 0;
    const flow: Flow = {
      key,
      label: inverse ? `${label} (korekcija)` : label,
      value: Math.abs(signed),
      kind:
        key === "provision_for_income_taxes"
          ? "tax"
          : signed > 0
            ? "income"
            : "expense",
    };
    (signed > 0 ? inputs : outputs).push(flow);
  }
  const profit = raw.income_after_income_taxes * scale;
  const residual = profit - sum;
  // At most half a reporting unit per rounded field, and never a material gap.
  const tolerance = Math.min(
    ((count + 1) * scale) / 2,
    Math.max(scale, Math.abs(raw.net_turnover * scale) * 0.001),
  );
  if (Math.abs(residual) > tolerance) return null;
  if (
    finite(raw.income_before_income_taxes) &&
    finite(raw.provision_for_income_taxes) &&
    Math.abs(
      (raw.income_before_income_taxes - raw.provision_for_income_taxes) *
        scale -
        profit,
    ) > tolerance
  )
    return null;
  if (Math.abs(residual) > 0.000001) {
    (residual > 0 ? inputs : outputs).push({
      key: "rounding",
      label: "Noapaļošanas starpība",
      value: Math.abs(residual),
      kind: "rounding",
    });
  }
  inputs.sort((a, b) => b.value - a.value);
  outputs.sort((a, b) => b.value - a.value);
  if (profit)
    (profit > 0 ? outputs : inputs).push({
      key: "result",
      label: profit > 0 ? "Peļņa pēc nodokļa" : "Zaudējumi pēc nodokļa",
      value: Math.abs(profit),
      kind: profit > 0 ? "profit" : "loss",
    });
  const total = inputs.reduce((n, f) => n + f.value, 0);
  return total > 0 && outputs.length
    ? { inputs, outputs, total, profit, rounding: residual }
    : null;
}
