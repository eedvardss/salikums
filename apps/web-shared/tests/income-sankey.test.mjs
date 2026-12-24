import test from "node:test";
import assert from "node:assert/strict";
import { incomeSankey } from "../lib/income-sankey.ts";
const report = (income, unit = "ONES") => ({
  raw: { metadata: { rounded_to_nearest: unit }, income },
});
const base = {
  net_turnover: 1000,
  by_function_cost_of_goods_sold: 600,
  by_function_administrative_expenses: 100,
  provision_for_income_taxes: 50,
  income_before_income_taxes: 300,
  income_after_income_taxes: 250,
  net_income: 200,
  extra_dividends: 50,
};
function conserved(d) {
  assert.ok(d);
  assert.ok(
    Math.abs(
      d.inputs.reduce((n, f) => n + f.value, 0) -
        d.outputs.reduce((n, f) => n + f.value, 0),
    ) < 1e-5,
  );
  assert.ok(
    [...d.inputs, ...d.outputs].every(
      (f) => f.value > 0 && Number.isFinite(f.value),
    ),
  );
}
test("uses after-tax result, not net income; does not double-count subtotals/dividends", () => {
  const d = incomeSankey(report({ ...base, by_function_gross_profit: 400 }));
  conserved(d);
  assert.equal(d.profit, 250);
  assert.equal(d.total, 1000);
  assert.equal(d.outputs.find((f) => f.key === "result").value, 250);
});
test("consolidated thousands are scaled and by-nature capitalized costs reconcile", () => {
  const d = incomeSankey(
    report(
      {
        net_turnover: 100,
        by_nature_labour_expenses: 80,
        by_nature_long_term_investment_expenses: 5,
        income_after_income_taxes: 25,
      },
      "THOUSANDS",
    ),
  );
  conserved(d);
  assert.equal(d.profit, 25000);
  assert.equal(d.total, 105000);
});
test("loss balances on input side without negative links", () => {
  const d = incomeSankey(
    report({
      ...base,
      by_function_cost_of_goods_sold: 1100,
      provision_for_income_taxes: 0,
      income_before_income_taxes: -200,
      income_after_income_taxes: -200,
    }),
  );
  conserved(d);
  assert.equal(d.inputs.find((f) => f.kind === "loss").value, 200);
});
test("negative expenses are explicit credits and negative inventory is a deduction", () => {
  const d = incomeSankey(
    report({
      net_turnover: 100,
      by_nature_inventory_change: -10,
      by_nature_material_expenses: -5,
      by_nature_labour_expenses: 60,
      income_after_income_taxes: 35,
    }),
  );
  conserved(d);
  assert.equal(
    d.inputs.find((f) => f.key === "by_nature_material_expenses").value,
    5,
  );
  assert.equal(
    d.outputs.find((f) => f.key === "by_nature_inventory_change").value,
    10,
  );
});
test("missing totals, unknown scale, ambiguous format and material unexplained gaps are unavailable", () => {
  for (const r of [
    report({ ...base, income_after_income_taxes: null }),
    report(base, "UNKNOWN"),
    report({ ...base, by_nature_labour_expenses: 100 }),
    report({ ...base, income_after_income_taxes: 150 }),
  ])
    assert.equal(incomeSankey(r), null);
});
test("minor rounding is explicitly labelled, never hidden in invented costs", () => {
  const d = incomeSankey(
    report({
      ...base,
      income_after_income_taxes: 251,
      income_before_income_taxes: 301,
    }),
  );
  conserved(d);
  assert.equal(d.rounding, 1);
  assert.equal(d.inputs.find((f) => f.kind === "rounding").value, 1);
});
