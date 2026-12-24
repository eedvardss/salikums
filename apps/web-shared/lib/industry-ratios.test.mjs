import assert from "node:assert/strict";
import test from "node:test";
import {
  DEFINITIONS,
  GROUPS,
  cohortDescription,
  coverageText,
  explain,
  formatValue,
  missingSummary,
  naceLabel,
  positionText,
  quartileBand,
  reasonText,
  stripLayout,
} from "./industry-ratios.ts";

const space = (text) => text.replace(/[\s  ]/g, " ");

function metric(overrides = {}) {
  return {
    key: "current_ratio",
    group: "liquidity",
    unit: "times",
    count: 100,
    missing_count: 20,
    missing_reasons: { invalid_denominator: 15, missing_input: 5 },
    p10: 0.8,
    q1: 1,
    median: 2,
    q3: 3,
    p90: 10,
    selected_value: 2.5,
    selected_percentile: 60,
    selected_reason: null,
    ...overrides,
  };
}

function data(overrides = {}) {
  return {
    registration_number: "40003900012",
    year: 2024,
    previous_year: 2023,
    scope: "class",
    industry: "4711",
    similar: false,
    size_range: null,
    snapshot_at: "2026-09-20T00:00:00",
    basis: "individual_calendar_year_EUR",
    status: "active",
    selected_excluded: true,
    quantile_method: "linear_n_minus_1",
    percentile_method: "midrank",
    min_distribution_count: 4,
    population_count: 120,
    company: {
      status: "active",
      report_id: "17",
      previous_report_id: "12",
      inputs: {
        turnover: 1250,
        previous_turnover: 1000,
        receivables: 300,
        previous_receivables: 200,
        current_assets: 500,
        current_liabilities: 200,
        gross_profit: 500,
        previous_gross_profit: 300,
        cost_of_sales: 750,
        previous_cost_of_sales: 700,
        profit_after_tax: null,
      },
    },
    metrics: [
      metric(),
      metric({
        key: "receivables_vs_turnover_growth",
        group: "earnings_quality",
        unit: "pp",
        selected_value: 25,
      }),
      metric({
        key: "gross_margin_change",
        group: "earnings_quality",
        unit: "pp",
        selected_value: 10,
      }),
      metric({
        key: "cash_conversion",
        group: "earnings_quality",
        selected_value: null,
        selected_percentile: null,
        selected_reason: "missing_input",
      }),
    ],
    ...overrides,
  };
}

test("every metric has a group, label and explained inputs", () => {
  const groups = new Set(GROUPS.map((g) => g.key));
  for (const [key, definition] of Object.entries(DEFINITIONS)) {
    assert.ok(definition.label && definition.formula, key);
    assert.ok(definition.inputs.length > 0, key);
  }
  assert.equal(groups.size, 5);
});

test("units format consistently and unknown stays a dash", () => {
  assert.equal(space(formatValue(1234567, "EUR")), "1 234 567 EUR");
  assert.equal(formatValue(-12.345, "percent"), "−12,3%");
  assert.equal(formatValue(0.456, "times"), "0,46×");
  assert.equal(space(formatValue(12345.6, "times")), "12 346×");
  assert.equal(space(formatValue(4.25, "pp")), "+4,3 pp");
  assert.equal(space(formatValue(-4.25, "pp")), "−4,3 pp");
  assert.equal(formatValue(0, "pp").trim().startsWith("0"), true);
  assert.equal(formatValue(null, "percent"), "—");
  assert.equal(formatValue(Number.NaN, "times"), "—");
  assert.equal(space(formatValue(-2500000, "EUR", true)), "−2,5 milj.");
});

test("cohort line names year, NACE, scope, basis and size filter", () => {
  assert.equal(naceLabel("4711"), "47.11");
  assert.equal(naceLabel("471"), "47.1");
  assert.equal(naceLabel("47"), "47");
  const plain = space(cohortDescription(data()));
  assert.match(plain, /^2024\. gads · NACE 47\.11 \(tā pati nozare\)/);
  assert.match(plain, /individuālo EUR gada pārskatu par pilnu kalendāro gadu/);
  const sized = space(
    cohortDescription(
      data({
        scope: "division",
        industry: "47",
        size_range: { min: 500.5, max: 2002 },
      }),
    ),
  );
  assert.match(sized, /NACE 47 \(nozares divīzija\)/);
  assert.match(sized, /apgrozījums 501–2002 EUR$/);
});

test("position uses the percentile band and never a missing company", () => {
  assert.deepEqual(
    [0, 1, 25, 25.1, 50, 75, 99.9, 100].map(quartileBand),
    [1, 1, 1, 2, 2, 3, 4, 4],
  );
  assert.equal(positionText(metric()), "60. procentile · 3. ceturtdaļa");
  assert.equal(
    positionText(metric({ selected_value: null, selected_percentile: null })),
    null,
  );
  assert.equal(space(coverageText(metric())), "n = 100 no 120");
});

test("strip spans the 10th–90th percentiles and pins extremes to an edge", () => {
  const strip = stripLayout(metric());
  assert.ok(strip.whisker[0] > 0 && strip.whisker[1] < 100);
  assert.ok(strip.box[0] < strip.median && strip.median < strip.box[1]);
  assert.ok(strip.marker > strip.median && strip.overflow === null);
  assert.equal(strip.zero, null);
  const above = stripLayout(metric({ selected_value: 1000 }));
  assert.deepEqual([above.marker, above.overflow], [100, "above"]);
  const below = stripLayout(metric({ selected_value: -1000, p10: -5 }));
  assert.deepEqual([below.marker, below.overflow], [0, "below"]);
  assert.ok(below.zero > 0 && below.zero < 100);
  // No position when the company is unknown, and no strip for small samples.
  assert.equal(
    stripLayout(metric({ selected_value: null, selected_percentile: null }))
      .marker,
    null,
  );
  assert.equal(stripLayout(metric({ q1: null, p10: null })), null);
  const flat = stripLayout(metric({ p10: 2, q1: 2, median: 2, q3: 2, p90: 2 }));
  assert.ok(flat.median > 0 && flat.median < 100);
});

test("explanations show the company's inputs, periods and result", () => {
  const ratio = explain("current_ratio", data());
  assert.equal(ratio.label, "Kopējā likviditāte");
  assert.equal(space(ratio.result), "500 EUR / 200 EUR = 2,5×");
  assert.deepEqual(
    ratio.inputs.map((i) => [i.field, i.period]),
    [
      ["balance.total_current_assets", "31.12.2024."],
      ["balance.current_liabilities", "31.12.2024."],
    ],
  );
  const growth = explain("receivables_vs_turnover_growth", data());
  assert.equal(
    space(growth.result),
    "Debitori +50%, apgrozījums +25%; starpība +25 pp",
  );
  assert.deepEqual(
    growth.inputs.map((i) => i.period),
    ["31.12.2023.", "31.12.2024.", "2023", "2024"],
  );
  const margin = explain("gross_margin_change", data());
  assert.equal(space(margin.result), "2023: 30%, 2024: 40%; izmaiņa +10 pp");
  const missing = explain("cash_conversion", data());
  assert.equal(missing.result, null);
  assert.equal(
    missing.inputs.find((i) => i.key === "profit_after_tax").value,
    "nav norādīts",
  );
});

test("missing peers are summarised by reason, largest first", () => {
  assert.deepEqual(missingSummary(metric(), 2024), [
    "15 — saucējs ir nulle vai negatīvs",
    "5 — pārskatā nav norādīts kāds no posteņiem",
  ]);
  assert.equal(
    reasonText("missing_previous", 2024),
    "nav salīdzināma 2023. gada pārskata",
  );
});

test("a long tail does not squash the middle half of the strip", () => {
  const strip = stripLayout(
    metric({
      p10: 0.9,
      q1: 1,
      median: 2,
      q3: 3,
      p90: 1000,
      selected_value: 50,
    }),
  );
  assert.ok(strip.box[1] - strip.box[0] > 15);
  const order = [strip.whisker[0], strip.box[0], strip.median, strip.box[1]];
  assert.deepEqual(
    order,
    [...order].sort((a, b) => a - b),
  );
  assert.ok(strip.marker > strip.box[1] && strip.marker < strip.whisker[1]);
});
