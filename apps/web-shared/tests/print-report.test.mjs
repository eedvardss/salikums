import test from "node:test";
import assert from "node:assert/strict";
import { barGeometry, procurementTotals } from "../lib/print-report.ts";

const row = (role, id, value, currency = "EUR", part = "") => ({
  role,
  Noslegta_liguma_dok_ID: id,
  Iepirkuma_dalas_nr: part,
  Aktuala_liguma_summa: value,
  Aktuala_liguma_summas_valuta: currency,
});

test("procurement totals count each contract once per role and only sum stated EUR values", () => {
  const totals = procurementTotals([
    row("Piegādātājs", "1", "100"),
    row("Piegādātājs", "1", "100", "EUR", "2"),
    row("Piegādātājs", "2", "50.5"),
    row("Piegādātājs", "3", ""),
    row("Piegādātājs", "4", "10", "LATI"),
    row("Pasūtītājs", "5", "7"),
  ]);
  assert.deepEqual(totals.supplier, { contracts: 4, eur: 150.5, unvalued: 2 });
  assert.deepEqual(totals.buyer, { contracts: 1, eur: 7, unvalued: 0 });
  assert.deepEqual(procurementTotals([]).supplier, {
    contracts: 0,
    eur: null,
    unvalued: 0,
  });
});

test("bar geometry keeps negatives below the zero line and gaps empty", () => {
  const { zero, bars } = barGeometry([10, -10, null, 0], 100, 40);
  assert.equal(zero, 20);
  assert.equal(bars[0].y, 0);
  assert.equal(bars[0].height, 20);
  assert.equal(bars[1].y, 20);
  assert.equal(bars[1].negative, true);
  assert.equal(bars[2], null);
  assert.equal(bars[3].height, 0);
});
