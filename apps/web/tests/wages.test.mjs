import test from "node:test";
import assert from "node:assert/strict";
import {
  wageForYear,
  wagePeriod,
  wageValue,
  wageChange,
  wageChangeAmount,
  wageUnavailable,
  wageChartPoints,
  wageNetRuleLines,
  wageNetValue,
} from "../lib/wages.ts";

const point = (period = "2026-Q2", extra = {}) => ({
  period,
  year: Number(period.slice(0, 4)),
  quarter: period.includes("Q") ? Number(period.at(-1)) : null,
  period_kind: period.includes("Q") ? "quarter" : "annual",
  estimated_monthly_gross_eur: 2746.02,
  status: "estimated",
  change_from: "2026-Q1",
  change_amount_eur: 580.92,
  change_percent: 26.83,
  ...extra,
});

test("report year selects its annual estimate instead of the latest VID quarter", () => {
  const annual2024 = point("2024", { estimated_monthly_gross_eur: 1500 });
  const annual2025 = point("2025", { estimated_monthly_gross_eur: 1800 });
  const latest = point("2026-Q2");
  const wages = {
    latest,
    history: [latest, point("2025-Q4"), annual2025, annual2024],
  };
  assert.equal(wageForYear(wages, 2024), annual2024);
  assert.equal(wageForYear(wages, 2025), annual2025);
  assert.equal(wageForYear(wages, 2023), null);
  assert.equal(wageForYear(wages), latest);
});

test("missing annual data uses only the newest quarter within the selected year", () => {
  const quarter = point("2024-Q3");
  const wages = {
    latest: point("2026-Q2"),
    history: [point("2024-Q1"), quarter, point("2025")],
  };
  assert.equal(wageForYear(wages, 2024), quarter);
  assert.equal(wageForYear(wages, 2023), null);
  assert.equal(wageForYear(wages, 2024, "annual"), null);
});

test("suppressed annual and quarterly records never fall back to earlier readable wages", () => {
  const annual = point("2025", { status: "small_group" });
  const quarter = point("2024-Q4", { status: "missing_contributions" });
  const wages = {
    latest: point("2026-Q2"),
    history: [annual, point("2025-Q4"), point("2024-Q1"), quarter],
  };
  assert.equal(wageForYear(wages, 2025), annual);
  assert.equal(wageValue(wageForYear(wages, 2025)), "—");
  assert.equal(wageForYear(wages, 2024), quarter);
  assert.equal(wageValue(wageForYear(wages, 2024)), "—");
});

test("chart mode selects the matching kind without mutating history", () => {
  const quarter = point("2025-Q4");
  const annual = point("2025");
  const wages = {
    latest: point("2026-Q2"),
    history: [quarter, annual, point("2025-Q1")],
  };
  const before = [...wages.history];
  assert.equal(wageForYear(wages, 2025, "quarter"), quarter);
  assert.equal(wageForYear(wages, 2025, "annual"), annual);
  assert.deepEqual(wages.history, before);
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
    "zero_contributions",
    "imprecise_contributions",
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

test("net estimate is shown only with an estimated gross and lists the year's rules", () => {
  const rules = {
    employee_insurance_rate: 0.105,
    contribution_ceiling_eur: 105300,
    non_taxable_minimum_eur: 510,
    income_tax_brackets: [
      { up_to_eur: 105300, rate: 0.255 },
      { up_to_eur: null, rate: 0.33 },
    ],
    differentiated_minimum_applied: false,
    assumptions: [],
    source_url: "https://www.vid.gov.lv/",
  };
  const estimated = point("2025", {
    estimated_monthly_net_eur: 1090.87,
    net_rules: rules,
  });
  assert.match(wageNetValue(estimated), /^≈ 1\s?091 €\/mēn\.$/);
  assert.equal(wageNetValue(point("2025", { status: "small_group" })), "—");
  assert.equal(wageNetValue(point("2025")), "—");
  assert.equal(wageNetValue(null), "—");
  const lines = wageNetRuleLines(rules);
  assert.match(lines[0], /10,5%/);
  assert.match(lines[1], /510 €/);
  assert.match(lines[2], /25,5% līdz .*105.*300 €, 33% virs .*105.*300 €/);
});
