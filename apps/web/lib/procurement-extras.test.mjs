import assert from "node:assert/strict";
import test from "node:test";
import {
  awardAmount,
  bisSafeUrl,
  eur,
  eurShort,
  sharePercent,
  yearBars,
} from "./procurement-extras.ts";

const space = (text) => text.replace(/\s/g, " ");
const SEARCH = "https://bis.gov.lv/bisp/lv/planned_constructions";

test("missing money is a dash, never a zero", () => {
  assert.equal(eur(null), "—");
  assert.equal(eur(undefined), "—");
  assert.equal(space(eur(0)), "0 €");
  assert.equal(space(eur(1234567.89)), "1 234 568 €");
});

test("short euros use Latvian units and keep small sums exact", () => {
  assert.equal(space(eurShort(4_307_400_000)), "4,31 mljrd. €");
  assert.equal(space(eurShort(1_285_714)), "1,3 milj. €");
  assert.equal(space(eurShort(450_000)), "450 tūkst. €");
  assert.equal(space(eurShort(9_500)), "9500 €");
  assert.equal(eurShort(null), "—");
});

test("an award states what its figure is and omits unknown amounts", () => {
  const tender = awardAmount({
    amount: 80000,
    amount_kind: "tender",
    currency: "EUR",
  });
  assert.equal(tender.label, "Uzvarējušā piedāvājuma summa");
  assert.equal(space(tender.text), "80 000 €");
  const framework = awardAmount({
    amount: 800_000_000,
    amount_kind: "framework_maximum",
    currency: "EUR",
  });
  assert.equal(framework.label, "Ietvara maksimālā summa");
  assert.equal(
    awardAmount({ amount: null, amount_kind: null, currency: null }),
    null,
  );
});

test("year bars scale to the largest year and give missing sums no bar", () => {
  const { bars, unit } = yearBars([
    { year: 2023, order_sum: 50 },
    { year: 2024, order_sum: 200 },
    { year: 2025, order_sum: null },
    { year: 2026, order_sum: 1 },
  ]);
  assert.equal(unit, "€");
  assert.deepEqual(
    bars.map((bar) => bar.height),
    [25, 100, 0, 3],
  );
  assert.deepEqual(
    bars.map((bar) => bar.label),
    ["50", "200", "—", "1"],
  );
  assert.deepEqual(yearBars([]).bars, []);
  assert.equal(yearBars([{ year: 2026, order_sum: 0 }]).bars[0].height, 0);
});

test("bar labels share one unit chosen from the largest year", () => {
  const millions = yearBars([
    { year: 2024, order_sum: 436_713.93 },
    { year: 2025, order_sum: 1_105_648.46 },
  ]);
  assert.equal(millions.unit, "milj. €");
  assert.deepEqual(
    millions.bars.map((bar) => bar.label),
    ["0,44", "1,11"],
  );
  const thousands = yearBars([
    { year: 2024, order_sum: 4_300 },
    { year: 2025, order_sum: 12_400 },
  ]);
  assert.equal(thousands.unit, "tūkst. €");
  assert.deepEqual(
    thousands.bars.map((bar) => bar.label),
    ["4", "12"],
  );
});

test("subcontracted share is a whole percentage or nothing", () => {
  assert.equal(space(sharePercent(0.287)), "29 %");
  assert.equal(sharePercent(null), null);
  assert.equal(space(sharePercent(0)), "0 %");
});

test("only bis.gov.lv links are used for the BIS search", () => {
  assert.equal(bisSafeUrl("https://evil.example/x"), SEARCH);
  assert.equal(bisSafeUrl(undefined), SEARCH);
  assert.equal(
    bisSafeUrl("https://bis.gov.lv/bisp/lv/help"),
    "https://bis.gov.lv/bisp/lv/help",
  );
});
