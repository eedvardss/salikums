import assert from "node:assert/strict";
import test from "node:test";
import { previousYearReport, sortReports } from "./financial.ts";

const report = (id, year, start = `${year}-01-01`, end = `${year}-12-31`) => ({
  id,
  year,
  period_start: start,
  period_end: end,
  type: "UGP",
  currency: "EUR",
});

test("reports sort newest period first, by year when the end is missing", () => {
  const rows = [
    report("a", 2021),
    report("b", 2023),
    { ...report("c", 2022), period_end: null },
  ];
  assert.deepEqual(
    sortReports(rows).map((r) => r.id),
    ["b", "c", "a"],
  );
  assert.deepEqual(
    rows.map((r) => r.id),
    ["a", "b", "c"],
    "the input is not reordered",
  );
});

test("the previous report is the whole year before over the same months", () => {
  const series = [
    report("2024", 2024),
    report("2023", 2023),
    report("2022", 2022),
  ];
  assert.equal(previousYearReport(series[0], series)?.id, "2023");
  assert.equal(previousYearReport(series[2], series), undefined);
});

test("no previous report for a short period or a shifted financial year", () => {
  const short = report("short", 2024, "2024-07-01", "2024-12-31");
  assert.equal(
    previousYearReport(short, [short, report("2023", 2023)]),
    undefined,
  );
  const shifted = report("2024", 2024, "2024-07-01", "2025-06-30");
  const calendar = report("2023", 2023);
  assert.equal(previousYearReport(shifted, [shifted, calendar]), undefined);
  const before = report("2023b", 2023, "2023-07-01", "2024-06-30");
  assert.equal(previousYearReport(shifted, [shifted, before])?.id, "2023b");
  assert.equal(previousYearReport(undefined, [calendar]), undefined);
});
