import { test } from "node:test";
import assert from "node:assert/strict";
import {
  explainEncumbrance,
  explainPlanning,
  explainZone,
  isExplained,
} from "../lib/encumbrance-explanations.ts";

// All 191 codes found in the locally cached VZD encumbrance packets, most frequent first
// (Rīga, Ķekava and four more municipalities; about one million records).
const RANKED = [
  "7312050201",
  "8317030100",
  "8317010100",
  "7312070202",
  "8317020100",
  "7315030100",
  "7312040100",
  "7312010300",
  "7312050101",
  "7312010102",
  "7312040200",
  "7312080101",
  "7312050601",
  "7312070301",
  "7312030100",
  "7312030303",
  "7314020101",
  "7311041000",
  "7312060100",
  "7312040700",
  "7312010101",
  "7311090900",
  "7312050500",
  "7311020400",
  "7312040300",
  "7316080100",
  "7312080701",
  "7311010300",
  "7314010602",
  "7313090100",
  "7314020102",
  "7311020105",
  "7313080300",
  "7312070101",
  "7312040600",
  "7311020102",
  "7314020202",
  "7313060000",
  "7312030302",
  "7311020101",
  "7314010700",
  "7312050102",
  "7312080102",
  "7313010700",
  "7312030601",
  "7311020103",
  "7312050602",
  "7313050000",
  "7312010400",
  "7314010106",
  "7314020201",
  "7312011000",
  "7312050103",
  "7312010202",
  "7312070401",
  "7311020110",
  "7312010201",
  "7314010104",
  "7314010202",
  "7312030501",
  "7311040300",
  "7313100200",
  "7312020102",
  "7314010105",
  "7312030301",
  "7312030402",
  "7312050603",
  "7311040900",
  "7312030401",
  "7313100100",
  "7312080103",
  "7313050300",
  "7312060200",
  "7316010105",
  "7313050400",
  "7311020107",
  "7311020106",
  "7313040000",
  "7314010604",
  "7316030100",
  "7312060300",
  "7311020104",
  "7311020206",
  "7313050600",
  "7313040300",
  "7316060500",
  "7312040400",
  "7314010204",
  "7312080702",
  "7314010302",
  "7311020300",
  "7312090100",
  "7312050300",
  "7312081400",
  "7313120100",
  "7313110100",
  "7315010100",
  "7313080500",
  "7312020101",
  "7311090600",
  "7312040301",
  "7312020103",
  "7316060400",
  "7316120100",
  "7312040900",
  "7315020100",
  "7311030100",
  "7312090600",
  "7313040200",
  "7311090700",
  "7313080100",
  "7313040700",
  "7312050400",
  "7312040500",
  "7313010200",
  "7312070201",
  "7314010502",
  "7312080200",
  "7314010203",
  "7311040500",
  "7312080703",
  "7311070200",
  "7313080400",
  "7313040400",
  "7316060200",
  "7314010304",
  "7316060300",
  "7312081300",
  "7312020900",
  "7312090300",
  "7311070100",
  "7313020600",
  "7311020203",
  "7311090200",
  "7316090100",
  "7311030500",
  "7311030700",
  "7312020400",
  "7311090300",
  "7313020300",
  "7312020801",
  "7313040600",
  "7312040800",
  "7316100100",
  "7311020207",
  "7312080801",
  "7311010100",
  "7314010504",
  "7313010400",
  "7313081010",
  "7313020500",
  "7311010200",
  "7311040800",
  "7311060100",
  "7312020104",
  "7313080200",
  "7312080400",
  "7311040700",
  "7316060802",
  "7312020802",
  "7311020205",
  "7312080802",
  "7313070000",
  "7313081020",
  "7311020204",
  "7311050200",
  "7311030600",
  "7314010503",
  "7312020500",
  "7312081500",
  "7311030300",
  "7316060801",
  "7313050500",
  "7316110100",
  "7316010102",
  "7313070600",
  "7314010402",
  "7312020710",
  "7316060100",
  "7312070102",
  "7313050200",
  "7316010104",
  "7313010100",
  "7313081030",
  "7312030502",
  "7313070300",
  "7314010403",
  "7311090800",
  "7311090100",
  "7313020100",
  "7314010404",
];
// Codes that exist only in the TAPIS restriction layer.
const TAPIS_ONLY = [
  "7312050802",
  "7312050801",
  "7312050803",
  "7312050202",
  "7311080101",
  "7311080102",
  "7312050804",
  "7311020202",
  "7311040400",
  "7311020201",
  "7312021100",
  "7314010303",
  "7311090500",
  "7312021200",
  "7312080500",
  "7316120300",
  "7316120400",
  "7316120500",
  "7316040100",
  "7311020109",
  "7314010603",
  "7312090500",
  "7311050300",
  "7312020105",
  "7311020108",
  "7312021000",
  "7316010103",
  "7313140100",
  "7316120200",
  "7312081100",
  "7311020111",
  "7312020602",
  "7311050100",
  "7316100200",
  "7311030900",
  "7311030200",
  "7311090400",
  "7316060600",
  "7316060700",
];
const TIN = [
  "1020600",
  "1020400",
  "1020101",
  "1020800",
  "1020301",
  "1020500",
  "1020703",
  "1020100",
  "1020102",
  "1020103",
  "1020104",
  "1020407",
  "1020105",
  "1020106",
  "1020700",
  "1020701",
  "1020107",
  "1020501",
  "1020300",
  "1020702",
  "1020401",
  "1020404",
  "1020704",
  "1020109",
  "1020200",
  "1020113",
  "1020502",
  "1020118",
  "1020108",
  "1020111",
  "1020403",
  "1020402",
  "1020110",
  "1020714",
  "1020116",
  "1020705",
  "1020128",
  "1020121",
  "1020125",
  "1020208",
  "1020114",
  "1020115",
  "1020706",
  "1020707",
  "1020708",
  "1020112",
  "1020119",
  "1020122",
  "1020709",
  "1020717",
  "1020134",
  "1020801",
  "1020120",
  "1020117",
  "1020124",
  "1020406",
  "1020710",
  "1020711",
  "1020712",
  "1020713",
  "1020715",
  "1020716",
  "1020302",
  "1020207",
  "1020201",
  "1020202",
  "1020203",
  "1020204",
  "1020205",
  "1020206",
  "1020131",
  "1020130",
  "1020141",
  "1020146",
  "1020126",
  "1020127",
  "1020123",
  "1020405",
  "1020505",
];
const RISK_ZONES = [
  "5209020001",
  "6211040001",
  "5208070003",
  "5208070005",
  "6401000002",
  "5208070001",
  "5208070004",
  "5208070009",
  "5209020002",
  "5208070007",
  "5208070008",
  "5208070002",
];

test("every ranked encumbrance code has a rule, not just the official name", () => {
  for (const code of [...RANKED, ...TAPIS_ONLY])
    assert.notEqual(
      explainEncumbrance(code, "x").matched,
      "official",
      `${code} falls back to the official name`,
    );
});

test("the top 60 codes have a sentence and a well-formed law reference", () => {
  for (const code of RANKED.slice(0, 60)) {
    const e = explainEncumbrance(
      code,
      "ekspluatācijas aizsargjoslas teritorija",
    );
    assert.ok(e.title.length > 20 && e.title.length < 260, code);
    assert.ok(e.title.endsWith("."), code);
    assert.ok(!/\.\. pants|undefined/.test(e.basis ?? ""), code);
  }
});

test("planning territory and risk zone codes are covered", () => {
  for (const code of TIN)
    assert.notEqual(
      explainPlanning(code, "Teritorija").matched,
      "official",
      code,
    );
  for (const code of RISK_ZONES)
    assert.notEqual(explainPlanning(code, "Kapsēta").matched, "official", code);
});

test("aviation far-zone, utilities and heritage read in plain words", () => {
  const radar = explainEncumbrance(
    "7312070202",
    "navigācijas tehniskā līdzekļa aviācijas gaisa kuģu lidojumu drošības nodrošināšanai tālās ietekmes zona",
  );
  assert.match(radar.title, /radionavigācijas/);
  assert.equal(radar.basis, "Aizsargjoslu likums, 21. un 50. pants");
  assert.equal(radar.severity, 1);
  const cable = explainEncumbrance("7312050201", "x");
  assert.equal(cable.merge, "utilities");
  assert.equal(cable.basis, "Aizsargjoslu likums, 16. un 45. pants");
  assert.match(explainEncumbrance("7312010201", "x").title, /Kanalizācijas/);
  assert.match(explainEncumbrance("7312010102", "x").title, /Ūdensvada/);
  assert.doesNotMatch(explainEncumbrance("7312050300", "x").title, /gaisvadu/);
  const unesco = explainEncumbrance("7314010700", "x");
  assert.equal(unesco.severity, 2);
  assert.equal(unesco.topic, "unesco");
  const monument = explainEncumbrance(
    "7314010602",
    "valsts nozīmes pilsētbūvniecības piemineklis",
  );
  assert.match(
    monument.title,
    /^Valsts nozīmes pilsētbūvniecības piemineklis — /,
  );
  assert.equal(monument.merge, "monuments");
  const flood = explainEncumbrance("7311020400", "x");
  assert.equal(flood.topic, "flood10");
  assert.equal(flood.severity, 2);
  const technical = explainEncumbrance("8317030100", "x");
  assert.equal(technical.severity, 0);
  assert.equal(technical.merge, "technical");
  assert.equal(explainEncumbrance("7312030401", "x").merge, "roads");
  assert.match(explainEncumbrance("7312030401", "x").title, /Dzelzceļa/);
});

test("category fallbacks and the official name come last", () => {
  assert.equal(
    explainEncumbrance("7312059999", "kaut kas jauns").matched,
    "rule",
  );
  const unknown = explainEncumbrance("7399999999", "jauns apgrūtinājuma veids");
  assert.equal(unknown.matched, "category");
  assert.match(unknown.title, /^Jauns apgrūtinājuma veids/);
  const odd = explainEncumbrance("12", "kaut kas");
  assert.equal(odd.matched, "official");
  assert.equal(odd.title, "Kaut kas");
  assert.ok(isExplained("7315030100"));
  assert.ok(!isExplained("12", "x"));
});

test("zoning is described in everyday words and keeps the official name", () => {
  const zone = explainZone("DzM · Mazstāvu dzīvojamās apbūves teritorija");
  assert.equal(zone.text, "mazstāvu dzīvojamā apbūve");
  assert.equal(zone.index, "DzM");
  assert.equal(zone.official, "Mazstāvu dzīvojamās apbūves teritorija");
  assert.equal(
    explainZone("Kaut kāda teritorija").text,
    "kaut kāda teritorija",
  );
});
