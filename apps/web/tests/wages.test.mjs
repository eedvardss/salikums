import test from "node:test";
import assert from "node:assert/strict";
import {
  wagePeriod,
  wageValue,
  wageChange,
  wageChangeAmount,
  wageUnavailable,
  wageChartPoints,
} from "../lib/wages.ts";

const point = (period = "2026-Q2", extra = {}) => ({
  period,
  period_kind: period.includes("Q") ? "quarter" : "annual",
  estimated_monthly_gross_eur: 2746.02,
  status: "estimated",
  change_from: "2026-Q1",
  change_amount_eur: 580.92,
  change_percent: 26.83,
  ...extra,
});
const text = (value) => value.replace(/\s/g, " ");

test("wage periods retain the VID quarter or annual context", () => {
  assert.equal(wagePeriod("2026-Q2"), "2026. 2. cet.");
  assert.equal(wagePeriod("2024"), "2024. gads");
  assert.equal(wagePeriod("unknown"), "unknown");
});

test("wages are labelled estimates and rounded to integer monthly EUR", () => {
  assert.match(text(wageValue(point())), /^≈ 2 ?746 €\/mēn\.$/);
  assert.equal(
    wageValue(point("2026-Q2", { estimated_monthly_gross_eur: 0 })),
    "≈ 0 €/mēn.",
  );
  assert.equal(wageValue(null), "—");
});

test("unavailable periods never reveal an estimate even if a value is present", () => {
  for (const status of [
    "small_group",
    "invalid_employees",
    "missing_contributions",
    "negative_contributions",
    "unsupported_year",
    "conflicting_records",
  ]) {
    const value = point("2026-Q2", { status });
    assert.equal(wageValue(value), "—");
    assert.equal(wageChange(value), "");
    assert.equal(wageChangeAmount(value), "");
    assert.notEqual(wageUnavailable(value), "");
  }
});

test("absolute and percentage changes use only the supplied comparable period", () => {
  assert.equal(wageChange(point()), "+26,8%");
  assert.equal(wageChangeAmount(point()), "+581 €");
  const missing = point("2026-Q2", {
    change_amount_eur: null,
    change_percent: null,
  });
  assert.equal(wageChange(missing), "");
  assert.equal(wageChangeAmount(missing), "");
  assert.equal(wageChange(point("2026-Q2", { change_from: null })), "");
});

test("zero comparison bases retain an absolute change without inventing a percentage", () => {
  const value = point("2026-Q2", {
    change_percent: null,
    change_amount_eur: 83.91,
  });
  assert.equal(wageChange(value), "+84 €");
  assert.equal(wageChangeAmount(value), "+84 €");
});

test("small changes rounded to zero carry no misleading positive or negative sign", () => {
  for (const change_percent of [-0.01, 0.01, -0, 0]) {
    assert.equal(wageChange(point("2026-Q2", { change_percent })), "0%");
  }
  for (const change_amount_eur of [-0.1, 0.1, -0, 0]) {
    assert.equal(
      wageChangeAmount(point("2026-Q2", { change_amount_eur })),
      "0 €",
    );
  }
  assert.equal(
    wageChange(point("2026-Q2", { change_percent: -0.05 })),
    "-0,1%",
  );
  assert.equal(
    wageChangeAmount(point("2026-Q2", { change_amount_eur: -0.5 })),
    "-1 €",
  );
});

test("the chart inserts missing quarters and preserves suppressed endpoints", () => {
  const result = wageChartPoints(
    [
      point("2026-Q2", { status: "small_group" }),
      point("2025-Q4", { estimated_monthly_gross_eur: 1500 }),
    ],
    "quarter",
  );
  assert.deepEqual(
    result.map((value) => [value.period, value.value]),
    [
      ["2025-Q4", 1500],
      ["2026-Q1", null],
      ["2026-Q2", null],
    ],
  );
  assert.equal(result[1].point, null);
  assert.equal(result[2].point.status, "small_group");
});

test("annual and quarterly histories remain distinct with annual gaps", () => {
  const history = [point("2026-Q1"), point("2025"), point("2023")];
  assert.deepEqual(
    wageChartPoints(history, "annual").map((value) => [
      value.period,
      value.value,
    ]),
    [
      ["2023", 2746.02],
      ["2024", null],
      ["2025", 2746.02],
    ],
  );
  assert.deepEqual(
    wageChartPoints(history, "quarter").map((value) => value.period),
    ["2026-Q1"],
  );
  assert.deepEqual(wageChartPoints([], "quarter"), []);
});
