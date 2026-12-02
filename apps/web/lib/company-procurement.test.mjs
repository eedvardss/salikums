import assert from "node:assert/strict";
import test from "node:test";
import {
  contractRowKeys,
  contractStats,
  uniqueSources,
  yearSpan,
} from "./company-procurement.ts";

const space = (text) => text?.replace(/\s/g, " ");
const row = (id, role, amount, currency = "EUR") => ({
  role,
  Noslegta_liguma_dok_ID: id,
  Liguma_dok_noslegsanas_datums: "01.02.2024",
  Aktuala_liguma_summa: amount,
  Aktuala_liguma_summas_valuta: currency,
});

test("year span: one year, a range, or nothing", () => {
  assert.equal(yearSpan(2020, 2020), "2020");
  assert.equal(yearSpan(2019, 2024), "2019–2024");
  assert.equal(yearSpan(null, 2024), "");
  assert.equal(yearSpan(2019, undefined), "");
});

test("no contract rows give no contract figure", () => {
  assert.deepEqual(contractStats([]), []);
});

test("a supplier-only company gets one plain contract figure", () => {
  const [stat, ...rest] = contractStats([
    row("1", "Piegādātājs", "100"),
    row("2", "Piegādātājs", "50"),
  ]);
  assert.equal(rest.length, 0);
  assert.equal(stat.label, "Līgumi");
  assert.equal(stat.value, "2");
  assert.match(space(stat.hint), /^kopsumma /);
  assert.doesNotMatch(stat.hint, /bez EUR/);
});

test("a buyer-only company is labelled as buyer", () => {
  const [stat] = contractStats([row("1", "Pasūtītājs", "100")]);
  assert.equal(stat.label, "Līgumi kā pasūtītājam");
});

test("both roles split into supplier then buyer figures", () => {
  const stats = contractStats([
    row("1", "Piegādātājs", "100"),
    row("2", "Pasūtītājs", "70"),
  ]);
  assert.deepEqual(
    stats.map((s) => s.label),
    ["Līgumi kā piegādātājam", "Līgumi kā pasūtītājam"],
  );
});

test("the hint flags contracts without an EUR sum, and is absent when none has one", () => {
  const [partly] = contractStats([
    row("1", "Piegādātājs", "100"),
    row("2", "Piegādātājs", "100", "USD"),
  ]);
  assert.match(partly.hint, /, daļai bez EUR summas$/);
  const [none] = contractStats([row("1", "Piegādātājs", "", "")]);
  assert.equal(none.hint, undefined);
});

test("sources are listed once by key, keeping the first position and the last copy", () => {
  const source = (key, title) => ({
    key,
    title,
    dataset_url: "",
    licence: "",
    acquired_at: "",
  });
  const merged = uniqueSources(
    [source("eis", "EIS 1"), source("iub", "IUB")],
    undefined,
    [source("eis", "EIS 2"), source("cat", "Katalogs")],
  );
  assert.deepEqual(
    merged.map((s) => s.title),
    ["EIS 2", "IUB", "Katalogs"],
  );
});

test("contract keys come from the role and document ID, not the position", () => {
  const rows = [
    row("7", "Piegādātājs", "100"),
    row("7", "Pasūtītājs", "100"),
    row("7", "Piegādātājs", "100"),
    { ...row("", "Piegādātājs", "5") },
    row("8", "Piegādātājs", "5"),
  ];
  assert.deepEqual(contractRowKeys(rows), [
    "Piegādātājs:7",
    "Pasūtītājs:7",
    "Piegādātājs:7:2",
    "#3",
    "Piegādātājs:8",
  ]);
  // Keys follow the row when the list order changes.
  assert.equal(contractRowKeys([rows[4], rows[0]])[0], "Piegādātājs:8");
});
