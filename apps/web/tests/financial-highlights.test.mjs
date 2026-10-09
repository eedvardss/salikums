import test from "node:test";
import assert from "node:assert/strict";
import {
  financialHighlights,
  previousComparable,
  periodLabel,
  signedNumber,
} from "../lib/financial-highlights.ts";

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
  assets: 50000,
  equity: 20000,
  employees: 3,
  cash: 5000,
  current_assets: 30000,
  current_liabilities: 20000,
  liabilities: 30000,
  operating_cash_flow: null,
  investing_cash_flow: null,
  financing_cash_flow: null,
  source: "UR gada pārskati",
  raw: { metadata: { rounded_to_nearest: "ONES", created_at: "2026-01-01" } },
  ...extra,
});
const kinds = (result) => result.highlights.map((h) => h.kind);
const find = (result, kind) => result.highlights.find((h) => h.kind === kind);
// Intl groups digits with a no-break space; normalize for readable patterns.
const text = (h) => h.text.replace(/ /g, " ");

test("negative equity uses the exact figure, typographic minus and balance date", () => {
  const r = report(2024, { equity: -12345 });
  const h = find(financialHighlights(r, [r]), "negative_equity");
  assert.equal(text(h), "Pašu kapitāls ir negatīvs: −12 345 EUR.");
  assert.equal(h.period, "31.12.2024.");
  assert.equal(h.tone, "negative");
  assert.deepEqual(
    h.inputs.map((i) => [i.field, i.value, i.reportId]),
    [["balance.equity", -12345, "2024"]],
  );
  assert.deepEqual(
    h.reports.map((x) => x.id),
    ["2024"],
  );
});

test("zero and positive equity are not negative; null equity is unavailable, not zero", () => {
  for (const equity of [0, 1]) {
    const r = report(2025, { equity });
    const result = financialHighlights(r, [r]);
    assert.equal(find(result, "negative_equity"), undefined);
    assert.ok(!result.unavailable.includes("pašu kapitāls"));
  }
  const r = report(2025, { equity: null });
  const result = financialHighlights(r, [r]);
  assert.equal(find(result, "negative_equity"), undefined);
  assert.ok(result.unavailable.includes("pašu kapitāls"));
});

test("consecutive losses count contiguous comparable years with after-tax profit", () => {
  const series = [
    report(2025, { profit_after_tax: -300 }),
    report(2024, { profit_after_tax: -200 }),
    report(2023, { profit_after_tax: -100 }),
    report(2022, { profit_after_tax: 50 }),
  ];
  const h = find(financialHighlights(series[0], series), "losses");
  assert.match(text(h), /negatīva 3 gadus pēc kārtas; 2025: −300 EUR/);
  assert.equal(h.period, "2023 – 2025");
  assert.deepEqual(
    h.reports.map((r) => r.id),
    ["2025", "2024", "2023"],
  );
  assert.match(h.notes[0], /2022: peļņa pēc nodokļiem 50 EUR/);
});

test("a missing year, a null value or a changed report type breaks the loss sequence", () => {
  const gap = [
    report(2025, { profit_after_tax: -1 }),
    report(2023, { profit_after_tax: -1 }),
  ];
  let h = find(financialHighlights(gap[0], gap), "losses");
  assert.equal(text(h), "Peļņa pēc nodokļiem ir negatīva: −1 EUR.");
  assert.equal(h.period, "2025");
  assert.match(h.notes[0], /Agrāka salīdzināma/);

  const unknown = [
    report(2025, { profit_after_tax: -1 }),
    report(2024, { profit_after_tax: null, profit: -5 }),
  ];
  h = find(financialHighlights(unknown[0], unknown), "losses");
  assert.equal(h.reports.length, 1);
  assert.match(h.notes[0], /2024: peļņa pēc nodokļiem nav norādīta/);

  const mixed = [
    report(2025, { profit_after_tax: -1 }),
    report(2024, { profit_after_tax: -1, type: "UKGP" }),
  ];
  assert.equal(
    find(financialHighlights(mixed[0], mixed), "losses").reports.length,
    1,
  );
  const currency = [
    report(2025, { profit_after_tax: -1 }),
    report(2024, { profit_after_tax: -1, currency: "USD" }),
  ];
  assert.equal(
    find(financialHighlights(currency[0], currency), "losses").reports.length,
    1,
  );
});

test("never substitutes the final annual result for missing after-tax profit", () => {
  const r = report(2025, { profit_after_tax: null, profit: -500 });
  const result = financialHighlights(r, [r]);
  assert.equal(find(result, "losses"), undefined);
  assert.ok(result.unavailable.includes("peļņa pēc nodokļiem"));
});

test("Latvian count agreement for 21 consecutive years", () => {
  const series = Array.from({ length: 21 }, (_, i) =>
    report(2025 - i, { profit_after_tax: -1 }),
  );
  assert.match(
    text(find(financialHighlights(series[0], series), "losses")),
    /21 gadu pēc kārtas/,
  );
});

test("working-capital deficit only with both totals and only when negative", () => {
  const r = report(2025, { current_assets: 1000, current_liabilities: 1500 });
  const h = find(financialHighlights(r, [r]), "working_capital_deficit");
  assert.equal(
    text(h),
    "Īstermiņa kreditori pārsniedz apgrozāmos līdzekļus par 500 EUR.",
  );
  assert.equal(text({ text: h.result }), "1000 EUR − 1500 EUR = −500 EUR");
  for (const patch of [
    { current_assets: null, current_liabilities: 1500 },
    { current_assets: 1000, current_liabilities: null },
  ]) {
    const x = report(2025, patch);
    const result = financialHighlights(x, [x]);
    assert.equal(find(result, "working_capital_deficit"), undefined);
    assert.ok(
      result.unavailable.includes(
        "apgrozāmo līdzekļu un īstermiņa kreditoru starpība",
      ),
    );
  }
  // Zero current assets is a real value and a deficit.
  const zero = report(2025, { current_assets: 0, current_liabilities: 10 });
  assert.ok(find(financialHighlights(zero, [zero]), "working_capital_deficit"));
  const equal = report(2025, { current_assets: 10, current_liabilities: 10 });
  assert.equal(
    find(financialHighlights(equal, [equal]), "working_capital_deficit"),
    undefined,
  );
});

test("cash to short-term liabilities needs both values and a positive denominator", () => {
  const r = report(2025, { cash: 11074000, current_liabilities: 472787000 });
  const h = find(financialHighlights(r, [r]), "cash_to_current_liabilities");
  assert.equal(
    text(h),
    "Nauda ir 2,3% no īstermiņa kreditoru summas: 11 074 000 pret 472 787 000 EUR.",
  );
  assert.equal(h.tone, "neutral");
  const zeroCash = report(2025, { cash: 0, current_liabilities: 10 });
  assert.match(
    find(
      financialHighlights(zeroCash, [zeroCash]),
      "cash_to_current_liabilities",
    ).text,
    /Nauda ir 0% /,
  );
  const large = report(2025, { cash: 676, current_liabilities: 19 });
  const multiple = find(
    financialHighlights(large, [large]),
    "cash_to_current_liabilities",
  );
  assert.equal(
    text(multiple),
    "Nauda ir 35,6 reizes lielāka par īstermiņa kreditoru summu: 676 pret 19 EUR.",
  );
  assert.equal(multiple.result, "676 EUR / 19 EUR = 35,6");
  const below = report(2025, { cash: 199, current_liabilities: 100 });
  assert.match(
    find(financialHighlights(below, [below]), "cash_to_current_liabilities")
      .text,
    /Nauda ir 199% no/,
  );
  for (const patch of [
    { cash: null },
    { current_liabilities: null },
    { current_liabilities: 0 },
    { cash: -5 },
  ]) {
    const x = report(2025, patch);
    const result = financialHighlights(x, [x]);
    assert.equal(find(result, "cash_to_current_liabilities"), undefined);
    assert.ok(
      result.unavailable.includes(
        "naudas attiecība pret īstermiņa kreditoriem",
      ),
    );
  }
});

test("turnover and profit changes show absolute and signed percentage with exact inputs", () => {
  const previous = report(2024, {
    id: "2045203",
    turnover: 1223605,
    profit_after_tax: 90643,
  });
  const current = report(2025, {
    id: "2230271",
    turnover: 1221109,
    profit_after_tax: 117173,
  });
  const result = financialHighlights(current, [current, previous]);
  const turnover = find(result, "turnover_change"),
    profit = find(result, "profit_change");
  assert.equal(
    text(turnover),
    "Apgrozījums pret 2024. gadu: −2496 EUR (−0,2%), no 1 223 605 līdz 1 221 109 EUR.",
  );
  assert.equal(turnover.tone, "negative");
  assert.equal(turnover.period, "2024 → 2025");
  assert.deepEqual(
    turnover.inputs.map((i) => [i.field, i.value, i.reportId]),
    [
      ["income.net_turnover", 1223605, "2045203"],
      ["income.net_turnover", 1221109, "2230271"],
    ],
  );
  assert.equal(
    text(profit),
    "Peļņa pēc nodokļiem pret 2024. gadu: +26 530 EUR (+29,3%), no 90 643 līdz 117 173 EUR.",
  );
  assert.equal(profit.tone, "positive");
  assert.deepEqual(kinds(result).slice(-2), [
    "turnover_change",
    "profit_change",
  ]);
});

test("percentage is omitted when the base is zero or negative", () => {
  for (const [before, now] of [
    [-1000, 2000],
    [-2000, -1000],
    [0, 500],
  ]) {
    const p = report(2024, { profit_after_tax: before }),
      r = report(2025, { profit_after_tax: now });
    const h = find(financialHighlights(r, [r, p]), "profit_change");
    assert.doesNotMatch(h.text, /%/);
    assert.match(h.notes[0], /nulle vai negatīva/);
  }
  const p = report(2024, { profit_after_tax: -1000 }),
    r = report(2025, { profit_after_tax: 2000 });
  assert.equal(
    text(find(financialHighlights(r, [r, p]), "profit_change")),
    "Peļņa pēc nodokļiem pret 2024. gadu: +3000 EUR, no −1000 līdz 2000 EUR.",
  );
});

test("a decline to zero is a valid −100% change, and no change is stated plainly", () => {
  const p = report(2024, { turnover: 1000 }),
    r = report(2025, { turnover: 0 });
  assert.match(
    text(find(financialHighlights(r, [r, p]), "turnover_change")),
    /−1000 EUR \(−100%\)/,
  );
  const same = report(2025, { turnover: 100000 });
  const h = find(
    financialHighlights(same, [same, report(2024)]),
    "turnover_change",
  );
  assert.equal(text(h), "Apgrozījums pret 2024. gadu nemainījās: 100 000 EUR.");
  assert.equal(h.tone, "neutral");
});

test("tiny bases relative to the source rounding unit do not get percentages", () => {
  const meta = { rounded_to_nearest: "THOUSANDS" };
  const p = report(2024, { turnover: 5000, raw: { metadata: meta } }),
    r = report(2025, { turnover: 9000, raw: { metadata: meta } });
  const h = find(financialHighlights(r, [r, p]), "turnover_change");
  assert.doesNotMatch(h.text, /%/);
  assert.match(h.notes[0], /noapaļojuma/);
});

test("rounding happens after calculation and small changes keep their sign", () => {
  const p = report(2024, { turnover: 1000000 }),
    r = report(2025, { turnover: 1000400 });
  assert.match(
    text(find(financialHighlights(r, [r, p]), "turnover_change")),
    /\+400 EUR \(0%\)/,
  );
  const q = report(2024, { turnover: 300 }),
    s = report(2025, { turnover: 400 });
  assert.match(
    text(find(financialHighlights(s, [s, q]), "turnover_change")),
    /\(\+33,3%\)/,
  );
  assert.equal(signedNumber(-0.04, 1, true), "0");
  assert.equal(signedNumber(0.06, 1, true), "+0,1");
  assert.equal(signedNumber(-12345.5, 1), "−12\u00a0345,5");
});

test("missing values on either side produce no change, never a change from zero", () => {
  for (const [before, now] of [
    [null, 100],
    [100, null],
  ]) {
    const p = report(2024, { turnover: before }),
      r = report(2025, { turnover: now });
    const result = financialHighlights(r, [r, p]);
    assert.equal(find(result, "turnover_change"), undefined);
    assert.ok(result.unavailable.includes("apgrozījuma izmaiņa"));
  }
});

test("changes require an adjacent, same-length, same-type and same-currency period", () => {
  const current = report(2025, { turnover: 200 });
  for (const previous of [
    report(2023, { turnover: 100 }),
    report(2024, { turnover: 100, type: "UKGP" }),
    report(2024, { turnover: 100, currency: "USD" }),
    report(2024, { turnover: 100, period_start: "2024-07-01" }),
    report(2024, { turnover: 100, period_end: "2024-11-30" }),
  ]) {
    const result = financialHighlights(current, [current, previous]);
    assert.equal(find(result, "turnover_change"), undefined);
    assert.ok(
      result.unavailable.includes("salīdzinājums ar iepriekšējo periodu"),
    );
  }
  // A short current period has no comparable predecessor either.
  const short = report(2025, { period_start: "2025-04-01" });
  assert.equal(previousComparable(short, [short, report(2024)]), undefined);
});

test("individual aliases compare; non-calendar fiscal years compare by contiguity", () => {
  const r = report(2025, { turnover: 200 }),
    p = report(2024, { turnover: 100, type: "individual" });
  assert.ok(find(financialHighlights(r, [r, p]), "turnover_change"));
  const fiscal = report(2025, {
      period_start: "2024-07-01",
      period_end: "2025-06-30",
      turnover: 200,
    }),
    before = report(2024, {
      period_start: "2023-07-01",
      period_end: "2024-06-30",
      turnover: 100,
    });
  const h = find(
    financialHighlights(fiscal, [fiscal, before]),
    "turnover_change",
  );
  assert.match(text(h), /pret 01\.07\.2023\.–30\.06\.2024\.: \+100 EUR/);
  assert.equal(periodLabel(fiscal), "01.07.2024.–30.06.2025.");
});

test("leap years are whole years", () => {
  const r = report(2025),
    p = report(2024);
  assert.equal(previousComparable(r, [r, p]), p);
  assert.equal(previousComparable(p, [p, report(2023)]).id, "2023");
});

test("the newest filing wins when two predecessors share a period", () => {
  const r = report(2025),
    older = report(2024, {
      id: "1",
      raw: {
        metadata: { rounded_to_nearest: "ONES", created_at: "2025-01-01" },
      },
    }),
    newer = report(2024, {
      id: "2",
      raw: {
        metadata: { rounded_to_nearest: "ONES", created_at: "2025-06-01" },
      },
    });
  assert.equal(previousComparable(r, [r, older, newer]).id, "2");
  assert.equal(previousComparable(r, [r, newer, older]).id, "2");
});

test("unknown scale, currency or dates produce no highlights", () => {
  for (const patch of [
    { currency: "UNKNOWN" },
    { period_end: null },
    { period_end: "2025-02-31" },
    { raw: { metadata: { rounded_to_nearest: "UNKNOWN" } } },
  ]) {
    const r = report(2025, { equity: -1, ...patch });
    const result = financialHighlights(r, [r]);
    assert.deepEqual(result.highlights, []);
    assert.equal(result.unavailable.length, 1);
  }
  assert.deepEqual(financialHighlights(undefined, []), {
    highlights: [],
    unavailable: [],
  });
});

test("a healthy single report only states the cash ratio; order is fixed", () => {
  const r = report(2025);
  assert.deepEqual(kinds(financialHighlights(r, [r])), [
    "cash_to_current_liabilities",
  ]);
  const p = report(2024, { profit_after_tax: 1 }),
    bad = report(2025, {
      equity: -1,
      profit_after_tax: -1,
      current_assets: 1,
      current_liabilities: 2,
      extraordinary_dividends: 10,
      profit: -11,
    });
  assert.deepEqual(kinds(financialHighlights(bad, [bad, p])), [
    "negative_equity",
    "losses",
    "working_capital_deficit",
    "cash_to_current_liabilities",
    "turnover_change",
    "profit_change",
    "extraordinary_dividends",
  ]);
});

test("extraordinary dividends keep both profit measures visible", () => {
  const r = report(2025, {
    profit_after_tax: 117173,
    profit: 100973,
    extraordinary_dividends: 16200,
  });
  const h = find(financialHighlights(r, [r]), "extraordinary_dividends");
  assert.equal(
    text(h),
    "Pārskatā norādītas ārkārtas dividendes 16 200 EUR; pārskata gada peļņa ir 100 973 EUR.",
  );
  assert.deepEqual(
    h.inputs.map((i) => i.field),
    [
      "income.extra_dividends",
      "income.net_income",
      "income.income_after_income_taxes",
    ],
  );
  for (const patch of [
    { extraordinary_dividends: 0 },
    { extraordinary_dividends: null },
  ]) {
    const x = report(2025, patch);
    assert.equal(
      find(financialHighlights(x, [x]), "extraordinary_dividends"),
      undefined,
    );
  }
});

test("wording stays factual", () => {
  const p = report(2024, { profit_after_tax: -5 }),
    r = report(2025, {
      equity: -1,
      profit_after_tax: -10,
      current_assets: 1,
      current_liabilities: 2,
      cash: 0,
    });
  const all = financialHighlights(r, [r, p])
    .highlights.map((h) => [h.text, ...h.notes].join(" "))
    .join(" ");
  assert.doesNotMatch(all, /risk|bīstam|slikt|labs|draud|maksātnespēj/i);
});
