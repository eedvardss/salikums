import test from "node:test";
import assert from "node:assert/strict";
import {
  financialInsights,
  comparisonConclusion,
  comparable,
  latestComparable,
  selectReport,
} from "../lib/financial-insights.ts";
const report = (year = 2025, extra = {}) => ({
  id: String(year),
  year,
  period_start: `${year}-01-01`,
  period_end: `${year}-12-31`,
  type: "UGP",
  currency: "EUR",
  turnover: 100000,
  profit_after_tax: 12000,
  profit: 12000,
  extraordinary_dividends: 0,
  raw: { metadata: { rounded_to_nearest: "ONES" } },
  ...extra,
});
const subject = (id, report, reports = [report]) => ({
  name: id,
  registrationNumber: id,
  report,
  reports,
});
const text = (facts) => facts.map((f) => f.text).join(" ");

test("source-backed 2025 example distinguishes after-tax profit from annual result", () => {
  const a = report(2025, {
    id: "2230271",
    turnover: 1221109,
    profit_after_tax: 117173,
    profit: 100973,
    extraordinary_dividends: 16200,
  });
  const b = report(2025, {
    id: "2319418",
    turnover: 1320439,
    profit_after_tax: 137826,
    profit: 137826,
  });
  const facts = financialInsights(
    subject("PARAUGFIRMA", a),
    subject("Testelota", b),
  );
  assert.equal(facts.length, 3);
  assert.match(text(facts), /8,1%/);
  assert.match(text(facts), /17,6%/);
  assert.doesNotMatch(text(facts), /36,5%/);
  assert.match(text(facts), /9,6%/);
  assert.match(text(facts), /10,4%/);
  assert.equal(facts.at(-1).id, "dividends-PARAUGFIRMA");
  assert.deepEqual(
    facts[0].sources.map((s) => s.report.id),
    ["2319418", "2230271"],
  );
});
test("swapping columns preserves the comparison direction and calculation", () => {
  const a = subject("A", report()),
    b = subject(
      "B",
      report(2025, { turnover: 120000, profit_after_tax: 10000 }),
    );
  assert.deepEqual(financialInsights(a, b)[0], financialInsights(b, a)[0]);
});
test("rejects self comparison", () =>
  assert.deepEqual(
    financialInsights(subject("A", report()), subject("A", report())),
    [],
  ));
test("rejects mismatched currency, dates, unknown scale, unsupported report types", () => {
  for (const patch of [
    { currency: "USD" },
    { currency: "UNKNOWN" },
    { period_start: "2025-02-01" },
    { period_end: null },
    { period_end: "2025-02-31" },
    { type: "UKGP" },
    { type: "BNAGP" },
    { raw: { metadata: { rounded_to_nearest: "UNKNOWN" } } },
  ]) {
    assert.equal(comparable(report(), report(2025, patch)), false);
    assert.deepEqual(
      financialInsights(
        subject("A", report()),
        subject("B", report(2025, patch)),
      ),
      [],
    );
  }
});
test("aliases compare but individual and consolidated do not", () => {
  assert.equal(
    comparable(report(), report(2025, { type: "individual" })),
    true,
  );
  assert.equal(
    comparable(report(), report(2025, { type: "consolidated" })),
    false,
  );
});
test("missing after-tax profit never falls back to final annual profit", () => {
  const facts = financialInsights(
    subject("A", report(2025, { profit_after_tax: null })),
    subject("B", report(2025, { turnover: 150000 })),
  );
  assert.equal(facts.length, 1);
  assert.doesNotMatch(text(facts), /peļņa|Peļņa/);
});
test("zero, tiny, negative and non-finite denominators do not generate percentage comparisons", () => {
  for (const value of [0, 1, 10, -1, NaN, Infinity, null]) {
    const facts = financialInsights(
      subject("A", report(2025, { turnover: value, profit_after_tax: value })),
      subject("B", report()),
    );
    assert.deepEqual(facts, []);
  }
});
test("zero final value is a valid 100 percent decline", () => {
  const p = report(2024),
    r = report(2025, { turnover: 0, profit_after_tax: 0 });
  assert.match(text(financialInsights(subject("A", r, [r, p]))), /100%/);
});
test("profit and loss transitions use amounts, not misleading percentages", () => {
  for (const [a, b] of [
    [-1000, 2000],
    [2000, -1000],
  ]) {
    const p = report(2024, { profit_after_tax: a }),
      r = report(2025, { profit_after_tax: b });
    const facts = financialInsights(subject("A", r, [r, p]));
    assert.match(facts[0].id, /transition/);
    assert.doesNotMatch(facts[0].text, /%/);
  }
});
test("narrowing losses are described correctly", () => {
  const p = report(2024, { profit_after_tax: -2000 }),
    r = report(2025, { profit_after_tax: -1000 });
  assert.match(
    text(financialInsights(subject("A", r, [r, p]))),
    /zaudējumi.*samazinājās/,
  );
});
test("opposing growth uses a contrast and exact after-tax measure", () => {
  const p = report(2024, { turnover: 1223605, profit_after_tax: 90643 }),
    r = report(2025, { turnover: 1221109, profit_after_tax: 117173 });
  const output = text(financialInsights(subject("PARAUGFIRMA", r, [r, p])));
  assert.match(output, /0,2%, bet/);
  assert.match(output, /29,3%/);
});
test("no trend across missing years, changed currencies or partial years", () => {
  for (const p of [
    report(2023),
    report(2024, { currency: "USD" }),
    report(2024, { period_start: "2024-07-01" }),
    report(2024, { period_start: "2023-12-01", period_end: "2024-11-30" }),
  ]) {
    assert.deepEqual(
      financialInsights(subject("A", report(2025, { turnover: 200000 }), [p])),
      [],
    );
  }
});
test("latest comparable pair skips newer incompatible periods and filters currency", () => {
  const pair = latestComparable(
    [report(2025), report(2024)],
    [report(2025, { period_start: "2025-07-01" }), report(2024)],
    "individual",
    "EUR",
  );
  assert.equal(pair[0].year, 2024);
  assert.equal(
    latestComparable([report()], [report()], "individual", "USD"),
    undefined,
  );
});
test("source precision protects thousand-rounded tiny baselines", () => {
  const r = report(2025, {
    turnover: 10000,
    profit_after_tax: 10000,
    raw: { metadata: { rounded_to_nearest: "THOUSANDS" } },
  });
  assert.deepEqual(
    financialInsights(subject("A", r), subject("B", report())),
    [],
  );
});
test("report selection uses filing revision and numeric IDs, independent of order", () => {
  const reports = [report(2025, { id: "9" }), report(2025, { id: "10" })];
  assert.equal(selectReport(reports, "individual").id, "10");
  assert.equal(selectReport(reports.reverse(), "individual").id, "10");
  const revision = report(2025, {
    id: "8",
    raw: { metadata: { created_at: "2026-09-28" } },
  });
  assert.equal(selectReport([...reports, revision], "individual").id, "8");
});
test("every insight carries its actual report inputs and finite numbers", () => {
  for (let i = 1; i <= 100; i++) {
    const a = report(2025, { turnover: 10000 * i, profit_after_tax: 500 * i }),
      b = report(2025, { turnover: 15000 * i, profit_after_tax: 800 * i });
    const facts = financialInsights(subject("A", a), subject("B", b));
    assert.ok(facts.length <= 3);
    assert.doesNotMatch(text(facts), /NaN|Infinity|undefined/);
    for (const fact of facts) {
      assert.ok(fact.calculations.length);
      assert.ok(fact.sources.every((s) => s.report === a || s.report === b));
    }
  }
});

const withTrend = (name, current, prior) => {
  const r = report(2025, current),
    p = report(2024, prior);
  return subject(name, r, [r, p]);
};
test("conclusion identifies the source-backed leader and survives swapping", () => {
  const a = withTrend(
    "PARAUGFIRMA",
    { turnover: 1221109, profit_after_tax: 117173 },
    { turnover: 1223605 },
  );
  const b = withTrend(
    "Testelota",
    { turnover: 1320439, profit_after_tax: 137826 },
    { turnover: 1117664 },
  );
  const c = comparisonConclusion(a, b);
  assert.equal(c.winner, "Testelota");
  assert.match(c.title, /Kopumā.*Testelota/);
  assert.equal(comparisonConclusion(b, a).title, c.title);
  assert.equal(c.evidence.sources.length, 4);
  assert.ok(Math.abs(c.measures[0].values[1] - 10.4379) < 0.001);
});
test("absolute company size does not decide the conclusion", () => {
  const a = withTrend(
    "Large",
    { turnover: 1200000, profit_after_tax: 120000 },
    { turnover: 1000000 },
  );
  const b = withTrend(
    "Small",
    { turnover: 120000, profit_after_tax: 12000 },
    { turnover: 100000 },
  );
  assert.equal(comparisonConclusion(a, b).winner, null);
  assert.match(comparisonConclusion(a, b).title, /nesniedz/);
});
test("opposing margin and growth produce a trade-off, not a winner", () => {
  const a = withTrend(
    "A",
    { turnover: 110000, profit_after_tax: 22000 },
    { turnover: 100000 },
  );
  const b = withTrend(
    "B",
    { turnover: 150000, profit_after_tax: 15000 },
    { turnover: 100000 },
  );
  const c = comparisonConclusion(a, b);
  assert.equal(c.winner, null);
  assert.match(c.title, /Rentabilitātē.*A.*izaugsmē.*B/);
});
test("losses and declining revenue qualify the better result", () => {
  for (const profit of [-5000, 10000]) {
    const a = withTrend(
      "A",
      { turnover: 90000, profit_after_tax: profit },
      { turnover: 100000 },
    );
    const b = withTrend(
      "B",
      { turnover: 80000, profit_after_tax: -10000 },
      { turnover: 100000 },
    );
    const c = comparisonConclusion(a, b);
    assert.equal(c.winner, "A");
    assert.match(
      c.title,
      profit < 0 ? /nestrādā ar peļņu/ : /apgrozījums sarūk/,
    );
    assert.doesNotMatch(c.title, /Kopumā/);
  }
});
test("missing prior or after-tax profit cannot produce an overall winner", () => {
  const a = withTrend(
    "A",
    { turnover: 150000, profit_after_tax: 30000 },
    { turnover: 100000 },
  );
  for (const b of [
    subject("B", report()),
    withTrend("B", { profit_after_tax: null }, {}),
  ]) {
    const c = comparisonConclusion(a, b);
    assert.equal(c.winner, null);
    assert.match(c.explanation, /trūkst/);
    assert.doesNotMatch(c.title, /Kopumā/);
  }
});
test("conclusions reject incompatible reports and self comparison", () => {
  const a = subject("A", report());
  assert.equal(comparisonConclusion(a, a), null);
  assert.equal(
    comparisonConclusion(a, subject("B", report(2025, { currency: "USD" }))),
    null,
  );
});
test("rounding uncertainty and tiny differences do not create a leader", () => {
  const raw = { metadata: { rounded_to_nearest: "THOUSANDS" } };
  const a = withTrend(
    "A",
    { turnover: 102000, profit_after_tax: 11000, raw },
    { turnover: 100000, raw },
  );
  const b = withTrend(
    "B",
    { turnover: 101000, profit_after_tax: 10000, raw },
    { turnover: 100000, raw },
  );
  const c = comparisonConclusion(a, b);
  assert.equal(c.winner, null);
  assert.match(c.title, /nesniedz/);
});
