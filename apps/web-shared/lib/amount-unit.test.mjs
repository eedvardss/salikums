import assert from "node:assert/strict";
import test from "node:test";
import { amountUnit } from "./amount-unit.ts";

const plain = (text) => text.replace(/\s/g, " ").replace("−", "-");
const shown = (amounts) => {
  const unit = amountUnit(amounts);
  return [unit.label("EUR"), ...amounts.map((a) => plain(unit.text(a)))];
};

test("a small company is shown to the euro", () => {
  assert.deepEqual(shown([4200, 75, -310, 0, null]), [
    "EUR",
    "4200",
    "75",
    "-310",
    "0",
    "—",
  ]);
});

test("a figure of a million turns the whole table to thousands", () => {
  assert.deepEqual(shown([999_999, -20_000]).slice(0, 1), ["EUR"]);
  assert.deepEqual(shown([2_500_400, 640_000, -31_000, 0, null]), [
    "Tūkst. EUR",
    "2500",
    "640",
    "-31",
    "0",
    "—",
  ]);
  assert.equal(shown([-1_000_000])[0], "Tūkst. EUR");
});

test("only a real zero reads as zero", () => {
  assert.deepEqual(shown([3_000_000, 90, -385, 4, 500, 0]).slice(2), [
    "0,09",
    "-0,4",
    "0,004",
    "1",
    "0",
  ]);
});

test("without any figure the unit is the plain currency", () => {
  assert.deepEqual(shown([null, null]), ["EUR", "—", "—"]);
});
