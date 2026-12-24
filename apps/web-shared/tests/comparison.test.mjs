import test from "node:test";
import assert from "node:assert/strict";
import {
  comparisonKinds,
  comparisonYears,
  comparisonReport,
  comparisonUrl,
  comparisonTimeline,
  comparisonChartValue,
} from "../lib/comparison.ts";
const report = (year, type = "UGP", extra = {}) => ({
  id: `${type}-${year}`,
  year,
  type,
  period_start: `${year}-01-01`,
  period_end: `${year}-12-31`,
  currency: "EUR",
  turnover: null,
  profit: 0,
  ...extra,
});
test("uses the newest common year rather than mixing latest years", () => {
  const years = comparisonYears(
    [report(2025), report(2024)],
    [report(2024), report(2023)],
    "individual",
  );
  assert.equal(years.preferred, 2024);
  assert.deepEqual(years.all, [2025, 2024, 2023]);
  assert.equal(comparisonReport([report(2024)], "individual", 2025), undefined);
});
test("canonical report kinds match aliases without mixing group accounts", () => {
  const a = [report(2025, "UKGP"), report(2024, "UGP")],
    b = [report(2025, "consolidated"), report(2024, "individual")];
  assert.equal(comparisonKinds(a, b).preferred, "individual");
  assert.equal(comparisonYears(a, b, "individual").preferred, 2024);
  assert.equal(comparisonReport(a, "individual", 2025), undefined);
  assert.equal(comparisonReport(a, "consolidated", 2025).type, "UKGP");
});
test("no common year keeps missing reports absent and missing values distinct from zero", () => {
  const a = [report(2025)],
    b = [report(2023)];
  assert.deepEqual(comparisonYears(a, b, "individual").common, []);
  assert.equal(comparisonYears(a, b, "individual").preferred, 2025);
  const r = comparisonReport(a, "individual", 2025);
  assert.equal(r.turnover, null);
  assert.equal(r.profit, 0);
  assert.equal(comparisonReport([], "individual", 2025), undefined);
  assert.equal(comparisonYears([], [], "individual").preferred, undefined);
});
test("report selection is deterministic and preserves actual period and currency", () => {
  const reports = [
    report(2025, "UGP", { id: "a", period_end: "2025-06-30" }),
    report(2025, "individual", {
      id: "b",
      period_start: "2025-07-01",
      currency: "USD",
    }),
  ];
  const r = comparisonReport(reports, "individual", 2025);
  assert.equal(r.id, "b");
  assert.equal(r.period_start, "2025-07-01");
  assert.equal(r.currency, "USD");
  assert.equal(
    comparisonReport([...reports].reverse(), "individual", 2025).id,
    "b",
  );
});
test("comparison URL supports either empty slot and prevents self comparison", () => {
  assert.equal(comparisonUrl("a", "b"), "/compare?left=a&right=b");
  assert.equal(comparisonUrl("a", "a"), "/compare?left=a");
  assert.equal(comparisonUrl(undefined, "b"), "/compare?right=b");
  assert.equal(comparisonUrl(), "/compare");
});

test("chart timelines align companies and keep missing years as gaps", () => {
  const a = [
    report(2020, "UGP", { turnover: 20 }),
    report(2022, "individual", { turnover: 0 }),
  ];
  const b = [
    report(2022, "UGP", { turnover: 12 }),
    report(2021, "UKGP", { turnover: 999 }),
  ];
  const points = comparisonTimeline(a, b, "individual");
  assert.deepEqual(
    points.map((p) => p.year),
    [2020, 2021, 2022],
  );
  assert.equal(points[0].right, undefined);
  assert.equal(points[1].left, undefined);
  assert.equal(points[1].right, undefined);
  assert.equal(comparisonChartValue(points[1].left, "turnover", "EUR"), null);
  assert.equal(comparisonChartValue(points[2].left, "turnover", "EUR"), 0);
  assert.equal(comparisonChartValue(points[2].right, "turnover", "EUR"), 12);
  assert.deepEqual(comparisonTimeline([], [], "individual"), []);
});
test("chart currency filtering never mixes money while employee counts remain comparable", () => {
  const r = report(2024, "UGP", {
    currency: "LVL",
    turnover: 100,
    employees: 7,
    profit: -5,
  });
  assert.equal(comparisonChartValue(r, "turnover", "EUR"), null);
  assert.equal(comparisonChartValue(r, "turnover", "LVL"), 100);
  assert.equal(comparisonChartValue(r, "profit", "LVL"), -5);
  assert.equal(comparisonChartValue(r, "employees", "EUR"), 7);
  assert.equal(
    comparisonChartValue({ ...r, currency: "UNKNOWN" }, "turnover", "UNKNOWN"),
    null,
  );
  assert.equal(
    comparisonChartValue({ ...r, turnover: NaN }, "turnover", "LVL"),
    null,
  );
});
