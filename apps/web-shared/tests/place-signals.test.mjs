import { test } from "node:test";
import assert from "node:assert/strict";
import {
  bboxAround,
  buildSignals,
  coverage,
  noiseSeverity,
  companyLocationQuery,
  summariseCompanies,
  parseNoiseCategory,
  parseTransactions,
  summariseTransactions,
} from "../lib/place-signals.ts";

const check = (id, status, severity, group = "Vide un riski") => ({
  id,
  group,
  label: id,
  status,
  summary: id,
  items: [],
  severity,
  source: { name: "x" },
});

test("bbox is centred and scales with latitude", () => {
  const [w, s, e, n] = bboxAround(24.1, 57, 100).split(",").map(Number);
  assert.ok(Math.abs((w + e) / 2 - 24.1) < 1e-6);
  assert.ok(Math.abs((s + n) / 2 - 57) < 1e-6);
  assert.ok(e - w > n - s);
});

test("noise categories parse from source codes and ranges", () => {
  assert.deepEqual(parseNoiseCategory("Lden5054"), {
    lower: 50,
    upper: 54,
    label: "50–54 dB",
  });
  assert.equal(parseNoiseCategory("Lnight4044")?.label, "40–44 dB");
  assert.equal(parseNoiseCategory("Lden75")?.label, "75+ dB");
  assert.equal(parseNoiseCategory("70-75")?.lower, 70);
  assert.equal(parseNoiseCategory("n/a"), null);
});

test("noise severity uses separate day and night limits", () => {
  assert.equal(noiseSeverity("day", "Lden5054"), 0);
  assert.equal(noiseSeverity("day", "Lden5559"), 1);
  assert.equal(noiseSeverity("day", "Lden6569"), 2);
  assert.equal(noiseSeverity("night", "Lnight4044"), 0);
  assert.equal(noiseSeverity("night", "Lnight4549"), 1);
  assert.equal(noiseSeverity("night", "Lnight5559"), 2);
  assert.equal(noiseSeverity("day", "unknown"), 1);
});

test("signals only include found checks, strongest first, capped", () => {
  const checks = [
    check("a", "clear", 3),
    check("b", "found", 1),
    check("c", "found", 3),
    check("d", "unavailable", 3),
    check("e", "found", 2),
    check("f", "found", 0),
  ];
  assert.deepEqual(
    buildSignals(checks, 2).map((s) => s.checkId),
    ["c", "e"],
  );
});

test("coverage separates answered, outside and unavailable", () => {
  const result = coverage([
    check("a", "found", 1),
    check("b", "clear", 0),
    check("c", "outside", 0),
    check("d", "unavailable", 0),
  ]);
  assert.deepEqual(result, {
    total: 4,
    answered: 2,
    outside: 1,
    unavailable: 1,
    found: 1,
  });
});

test("transactions ignore clusters, dedupe and sort newest first", () => {
  const items = parseTransactions([
    { properties: { cluster: true } },
    {
      properties: {
        transactionId: "1",
        transactionDate: "2019-01-02T00:00:00",
        transactionAmount: "40000",
      },
    },
    {
      properties: {
        transactionId: "2",
        transactionDate: "2020-05-06T00:00:00",
        transactionAmount: "120000",
      },
    },
    { properties: { transactionId: "2", transactionDate: "2020-05-06" } },
  ]);
  assert.deepEqual(
    items.map((i) => i.id),
    ["2", "1"],
  );
  assert.match(
    summariseTransactions(items),
    /2 darījumi · jaunākais 06\.05\.2020\./,
  );
  assert.equal(summariseTransactions([]), "Ēkā reģistrētu darījumu nav");
});

test("company location query puts the city first and drops the postcode", () => {
  assert.equal(
    companyLocationQuery("Dzirnparauga iela 105B, Rīga, LV-1011"),
    "Rīga, Dzirnparauga iela 105B",
  );
  assert.equal(companyLocationQuery("Rīga"), "Rīga");
});

test("company summary counts only active companies and flags partial pages", () => {
  const result = summariseCompanies(60, [
    { status: "active", turnover: 100, employees: 5 },
    { status: "active", turnover: null, employees: 7 },
    { status: "inactive", turnover: 900, employees: 90 },
  ]);
  assert.deepEqual(result, {
    total: 60,
    active: 2,
    complete: false,
    employees: 12,
    turnover: 100,
  });
  assert.equal(summariseCompanies(0, []).turnover, null);
});
