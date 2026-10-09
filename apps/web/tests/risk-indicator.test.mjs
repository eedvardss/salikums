import test from "node:test";
import assert from "node:assert/strict";
import { altmanZ, isFinancialIndustry, zoneOf } from "../lib/risk-indicator.ts";
import { companySignals } from "../lib/signals.ts";

const report = (year = 2025, extra = {}, raw = {}) => ({
  id: String(year),
  year,
  period_start: `${year}-01-01`,
  period_end: `${year}-12-31`,
  type: "UGP",
  currency: "EUR",
  turnover: 200000,
  profit_after_tax: 8000,
  profit: 8000,
  extraordinary_dividends: 0,
  assets: 100000,
  equity: 50000,
  employees: 3,
  cash: 5000,
  current_assets: 60000,
  current_liabilities: 30000,
  liabilities: 50000,
  operating_cash_flow: null,
  investing_cash_flow: null,
  financing_cash_flow: null,
  source: "UR gada pārskati",
  raw: {
    metadata: { rounded_to_nearest: "ONES", created_at: "2026-01-01" },
    income: { income_before_income_taxes: 8000, interest_expenses: 2000 },
    balance: { total_equities: 100000 },
    ...raw,
  },
  ...extra,
});
const capital = [
  {
    amount: 10000,
    currency: "EUR",
    date_from: "2018-04-27",
    equity_capital_type: "PAID_UP_EQUITY",
  },
];
const two = [report(2025), report(2024)];
const z = (
  selected = two[0],
  reports = two,
  industry = "6920",
  rows = capital,
) => altmanZ(selected, reports, industry, rows);

test("Z″ combines the four weighted ratios from stated inputs", () => {
  const result = z();
  const [x1, x2, x3, x4] = result.terms;
  assert.equal(x1.ratio, 0.3);
  assert.equal(x2.ratio, 0.4);
  assert.equal(x3.ratio, 0.1);
  assert.equal(x4.ratio, 1);
  assert.ok(Math.abs(result.score - 4.994) < 1e-9);
  assert.equal(result.zone, "safe");
  assert.equal(x2.inputs[1].field, "register.equity_capital");
  assert.ok(result.terms.every((t) => t.inputs.every((i) => i.period)));
});

test("zones follow the 1,1 and 2,6 limits", () => {
  assert.equal(zoneOf(2.61), "safe");
  assert.equal(zoneOf(2.6), "grey");
  assert.equal(zoneOf(1.1), "grey");
  assert.equal(zoneOf(1.09), "distress");
});

test("thousands-scaled income lines are converted to the report's units", () => {
  const scaled = report(
    2025,
    { assets: 100000000 },
    {
      metadata: { rounded_to_nearest: "THOUSANDS" },
      income: { income_before_income_taxes: 8000, interest_expenses: 2000 },
      balance: { total_equities: 100000 },
    },
  );
  const result = z(scaled, [scaled, report(2024)]);
  assert.equal(result.terms[2].inputs[0].value, 8000000);
});

test("nothing is shown unless every input exists", () => {
  for (const missing of [
    { assets: null },
    { equity: null },
    { current_assets: null },
    { current_liabilities: null },
  ])
    assert.equal(z(report(2025, missing)), null);
  const noInterest = report(
    2025,
    {},
    { income: { income_before_income_taxes: 8000, interest_expenses: null } },
  );
  assert.equal(z(noInterest), null);
  assert.equal(z(report(2025, {}, { balance: {} })), null);
  assert.equal(z(two[0], two, "6920", []), null);
});

test("no liabilities or no assets cannot give a ratio", () => {
  assert.equal(
    z(report(2025, {}, { balance: { total_equities: 50000 } })),
    null,
  );
  assert.equal(z(report(2025, { assets: 0 })), null);
});

test("only an individual, annual, EUR report with two years of reports", () => {
  assert.equal(z(report(2025, { type: "UKGP" })), null);
  assert.equal(z(report(2025, { currency: "USD" })), null);
  assert.equal(z(report(2025, { period_start: "2025-07-01" })), null);
  assert.equal(z(two[0], [two[0]]), null);
  assert.equal(
    z(two[0], [two[0], report(2024, { type: "UKGP" })]),
    null,
    "a consolidated year does not count",
  );
  assert.equal(z(two[0], [two[0], report(2025, { id: "x" })]), null);
});

test("banks and insurers (NACE K) and unknown industries are excluded", () => {
  for (const code of ["6419", "64", "6511", "6622"])
    assert.equal(isFinancialIndustry(code), true);
  for (const code of ["6310", "6920", "5110"])
    assert.equal(isFinancialIndustry(code), false);
  assert.equal(z(two[0], two, "6419"), null);
  assert.equal(z(two[0], two, null), null);
});

test("capital is used only when it cannot have changed since the balance date", () => {
  const later = [{ ...capital[0], date_from: "2025-08-28" }];
  assert.notEqual(z(two[0], two, "6920", later), null);
  assert.equal(z(two[1], two, "6920", later), null);
  assert.equal(z(two[0], two, "6920", [...capital, ...capital]), null);
  assert.equal(
    z(two[0], two, "6920", [
      { ...capital[0], equity_capital_type: "REGISTERED_EQUITY" },
    ]),
    null,
  );
  assert.equal(
    z(two[0], two, "6920", [{ ...capital[0], currency: "LVL" }]),
    null,
  );
});

const profile = (extra = {}) => ({
  sections: [],
  rating: null,
  register_facts: null,
  ...extra,
});

test("signals count only existing official records, with source and date", () => {
  assert.deepEqual(companySignals(profile(), report(), null), []);
  const signals = companySignals(
    profile({
      sections: [
        {
          id: "insolvency_legal_person_proceeding",
          rows: [
            {
              proceeding_form: "INSOLVENCY",
              proceeding_started_on: "2008-02-19",
              proceeding_ended_on: null,
            },
          ],
        },
        { id: "liquidations", rows: [{ date_from: "2003-11-20" }] },
      ],
      rating: {
        value: "C",
        description: "Pārkāpumi saistību izpildē",
        date: "12.08.2026",
      },
    }),
    report(2025, { equity: -5 }),
    {
      counts: { identifier: 0, register_link: 0, name: 2, hidden: 1 },
      lists: "ES 22.09.2026.",
    },
  );
  assert.deepEqual(
    signals.map((s) => s.key),
    ["proceedings", "liquidation", "sanctions", "equity", "rating"],
  );
  assert.match(
    signals[0].text,
    /Maksātnespējas process: 1 ieraksts, 1 bez beigu datuma/,
  );
  assert.match(signals[0].source, /19\.02\.2008\./);
  assert.match(signals[2].text, /2 iespējamas vārda sakritības/);
  assert.equal(signals[2].source, "ES 22.09.2026.");
});

test("hidden-only sanctions matches and an ordinary VID rating give no signal", () => {
  const rated = profile({
    rating: { value: "B", description: "x", date: "1" },
  });
  assert.deepEqual(companySignals(rated, report(), null), []);
  assert.deepEqual(
    companySignals(rated, report(), {
      counts: { identifier: 0, register_link: 0, name: 0, hidden: 3 },
      lists: "ES",
    }),
    [],
  );
});
