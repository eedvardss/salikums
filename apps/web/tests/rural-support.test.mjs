import { test } from "node:test";
import assert from "node:assert/strict";
import { fundGroups, periodBars, periodTitle } from "../lib/rural-support.ts";

const source = (values = {}) => ({
  key: "lad:eu_payments:2025",
  kind: "eu_payments",
  year: 2025,
  period_start: "2024-10-16",
  period_end: "2025-10-15",
  partial: false,
  ...values,
});
const crisis = source({
  key: "lad:crisis_aid:2026",
  kind: "crisis_aid",
  year: 2026,
  period_start: "2026-01-01",
  period_end: "2026-08-07",
  partial: true,
});
const row = (values) => ({
  source: "lad:eu_payments:2025",
  year: 2025,
  fund: "ELGF",
  eu_amount: 0,
  national_amount: 0,
  lines: 1,
  ...values,
});

test("a period is named by its financial year or by the calendar year paid so far", () => {
  assert.equal(
    periodTitle(source()),
    "2025. fin. gads (16.10.2024.–15.10.2025.)",
  );
  assert.equal(periodTitle(crisis), "2026. gads līdz 07.08.2026.");
});

test("one stacked bar per period, oldest first, sized against the largest", () => {
  const bars = periodBars(
    [
      row({
        source: crisis.key,
        year: 2026,
        eu_amount: 50,
        national_amount: 50,
      }),
      row({ eu_amount: 300, national_amount: 100 }),
      row({ fund: "ELFLA", eu_amount: 100, national_amount: 100 }),
    ],
    [crisis, source()],
  );
  assert.deepEqual(
    bars.map((b) => [b.label, b.caption, b.eu, b.national, b.total]),
    [
      ["2025", "fin. gads", 400, 200, 600],
      ["2026", "līdz 07.08", 50, 50, 100],
    ],
  );
  assert.ok(Math.abs(bars[0].euHeight + bars[0].nationalHeight - 100) < 1e-9);
  assert.ok(Math.abs(bars[1].euHeight + bars[1].nationalHeight - 100 / 6) < 3);
});

test("periods without a known source and missing amounts draw nothing", () => {
  assert.deepEqual(periodBars([row({ source: "lad:other" })], [source()]), []);
  const [bar] = periodBars(
    [row({ eu_amount: null, national_amount: null })],
    [source()],
  );
  assert.equal(bar.total, 0);
  assert.equal(bar.euHeight, 0);
});

test("measures are summed per fund over periods and sorted by size", () => {
  const measure = (values) => ({
    source: "lad:eu_payments:2025",
    fund: "ELGF",
    measure_code: "I.1",
    measure_name: "Pamatatbalsts",
    eu_amount: 10,
    national_amount: 0,
    ...values,
  });
  const groups = fundGroups([
    measure({ measure_code: "I.4", measure_name: null, eu_amount: 5 }),
    measure({}),
    measure({ source: crisis.key, eu_amount: 40, national_amount: 20 }),
    measure({ fund: "ELFLA", measure_code: "V.4", eu_amount: 500 }),
  ]);
  assert.deepEqual(
    groups.map((g) => [g.fund, g.total]),
    [
      ["ELFLA", 500],
      ["ELGF", 75],
    ],
  );
  const elgf = groups[1];
  assert.deepEqual(
    elgf.measures.map((m) => [m.code, m.name, m.eu, m.national]),
    [
      ["I.1", "Pamatatbalsts", 50, 20],
      ["I.4", "I.4", 5, 0],
    ],
  );
  assert.match(groups[0].label, /^ELFLA · /);
});
