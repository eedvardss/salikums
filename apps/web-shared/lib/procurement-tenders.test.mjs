import assert from "node:assert/strict";
import test from "node:test";
import { countdown, cpvText, percent, tenderValue } from "./procurement.ts";

const space = (text) => text.replace(/\s/g, " ");
const value = (overrides) => ({
  kind: "estimated",
  amount: null,
  min: null,
  max: null,
  currency: "EUR",
  ...overrides,
});

test("countdown uses Latvian day forms and names today and tomorrow", () => {
  assert.equal(countdown(0), "Šodien");
  assert.equal(countdown(1), "Rīt");
  assert.equal(countdown(2), "2 dienas");
  assert.equal(countdown(11), "11 dienas");
  assert.equal(countdown(21), "21 diena");
});

test("tender value is shown only when the source publishes one", () => {
  assert.equal(tenderValue(null), null);
  const estimated = tenderValue(value({ amount: 500000 }));
  assert.equal(estimated.label, "Paredzamā līgumcena");
  assert.equal(space(estimated.text), "500 000 EUR");
  const range = tenderValue(value({ kind: "range", min: 140000, max: 199500 }));
  assert.equal(range.label, "Līgumcenas diapazons");
  assert.equal(space(range.text), "140 000–199 500 EUR");
  assert.equal(
    space(tenderValue(value({ kind: "range", max: 5000 })).text),
    "līdz 5000 EUR",
  );
  assert.equal(tenderValue(value({ kind: "range" })), null);
  assert.equal(tenderValue(value({})), null);
  assert.equal(
    tenderValue(value({ kind: "lots_sum", amount: 12.5 })).label,
    "Daļu paredzamās līgumcenas kopā",
  );
});

test("CPV text prefers the published label; shares use Latvian format", () => {
  assert.equal(
    cpvText({ code: "45000000-7", label: "Celtniecības darbi" }),
    "Celtniecības darbi (45000000-7)",
  );
  assert.equal(cpvText({ code: "45000000-7", label: null }), "CPV 45000000-7");
  assert.equal(space(percent(0.285)), "28,5 %");
});
