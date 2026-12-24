import { test } from "node:test";
import assert from "node:assert/strict";
import {
  asOfLabel,
  historicalArrearsLines,
  isWaterArrearsLayer,
  WATER_ARREARS_KIND,
  WATER_ARREARS_LAYERS,
  waterArrearsInspection,
  waterArrearsLabel,
  waterArrearsSummary,
} from "../lib/map-water-arrears.ts";

const stats = {
  total_rows: 9,
  parsed_buildings: 5,
  matched_exact: 3,
  matched_key: 1,
  ambiguous: 0,
  unmatched: 1,
  excluded_duplicate_rows: 2,
  excluded_duplicate_buildings: 1,
  outside_riga_rows: 1,
  non_positive_rows: 1,
  sum_matched_eur: 4111.1,
};
const real = {
  available: true,
  provider: "Rīgas ūdens",
  kind: "reported-debt",
  asOf: "2026-05-05",
  sourceUrl: "https://www.rigasudens.lv/sites/default/files/06.05.2026.pdf",
  fixture: false,
  importedAt: "2026-12-02T10:00:00+00:00",
  statistics: stats,
};
const nbsp = (text) => text.replace(/[  ]/g, " ");

test("the layer is a national GeoJSON snapshot under housing costs", () => {
  const layer = WATER_ARREARS_LAYERS[WATER_ARREARS_KIND];
  assert.equal(layer.group, "Mājokļa izmaksas");
  assert.equal(layer.type, "geojson");
  assert.equal(layer.dataUrl, "/api/v1/map/utilities/water-arrears.geojson");
  assert.ok(isWaterArrearsLayer("waterArrears"));
  assert.ok(!isWaterArrearsLayer("heatTariffs"));
  const description = WATER_ARREARS_LAYERS.waterArrears.description;
  for (const phrase of [
    "Vēsturisks",
    "nevis pašreizējais",
    "visas mājas",
    "nevis 0 €",
    "nav rādītas",
  ])
    assert.ok(description.includes(phrase), phrase);
});

test("the label is dated from the snapshot and marks test data", () => {
  assert.equal(asOfLabel("2026-05-05"), "05.05.2026");
  assert.equal(asOfLabel("05.05.2026"), "");
  assert.equal(
    waterArrearsLabel(real),
    "Ūdens maksājumu parādi (ziņoti uz 05.05.2026)",
  );
  assert.equal(
    waterArrearsLabel({ ...real, fixture: true, asOf: "2026-12-01" }),
    "TESTA DATI · Ūdens maksājumu parādi (ziņoti uz 01.12.2026)",
  );
  assert.equal(
    waterArrearsLabel(undefined),
    "Ūdens maksājumu parādi (vēsturisks pārskats)",
  );
  assert.equal(
    waterArrearsLabel({ available: false, reason: "not-loaded" }),
    "Ūdens maksājumu parādi (vēsturisks pārskats)",
  );
});

test("the summary never presents missing data as zero", () => {
  assert.equal(waterArrearsSummary(undefined), "");
  assert.match(
    waterArrearsSummary({ available: false, reason: "not-loaded" }),
    /nav ielādēti.*nenozīmē 0 €/,
  );
  assert.match(
    waterArrearsSummary({ available: false, reason: "not-approved" }),
    /netiek publicēts/,
  );
  assert.equal(
    waterArrearsSummary(real),
    "4 ēkas kartē · 2 nepiesaistītas adreses nav rādītas",
  );
  assert.equal(
    waterArrearsSummary({
      ...real,
      statistics: {
        ...stats,
        matched_exact: 20,
        unmatched: 0,
        excluded_duplicate_buildings: 0,
      },
    }),
    "21 ēka kartē",
  );
});

test("a clicked building shows address, amount, date, source and the caveat", () => {
  const item = waterArrearsInspection({
    id: "water-arrears-reported-debt-1",
    reportKind: "reported-debt",
    address: "Testupes iela 14, Rīga, LV-1004",
    reportAddress: "Testupes iela 14, Rīga, LV-1004",
    amount: 12345.5,
    asOf: "2026-05-05",
    sourceUrl: real.sourceUrl,
    fixture: false,
  }).items[0];
  assert.equal(nbsp(item.title), "12 345,50 € · ūdens parāds uz 05.05.2026");
  assert.equal(item.url, real.sourceUrl);
  assert.deepEqual(
    item.facts.map((fact) => fact.label),
    ["Adrese", "Ēkas kopējais parāds", "Stāvoklis uz", "Avots", "Piezīme"],
  );
  assert.equal(nbsp(item.facts[1].value), "12 345,50 EUR");
  assert.match(
    item.facts[4].value,
    /nevis pašreizējais atlikums.*nevis iedzīvotāja/,
  );
});

test("test data and differing report addresses are spelled out in the popup", () => {
  const item = waterArrearsInspection({
    id: "x",
    reportKind: "repayment-agreement",
    address: "Kārļa Valdemāriņa iela 77, Rīga, LV-1013",
    reportAddress: "Kārļa Valdemāriņa iela 77, Rīga",
    amount: 99.99,
    asOf: "2026-12-01",
    sourceUrl: "https://fixture.invalid/testa-dati/02.12.2026_MP.pdf",
    fixture: true,
  }).items[0];
  assert.ok(
    item.title.startsWith("TESTA DATI · 99,99 € · vienošanās atlikums"),
  );
  assert.equal(item.facts[0].label, "TESTA DATI");
  assert.ok(item.facts.some((fact) => fact.label === "Adrese pārskatā"));
  assert.ok(item.facts.some((fact) => fact.label === "Vienošanās atlikums"));
});

const history = (status, extra = {}) => ({
  status,
  provider: "Rīgas ūdens",
  asOf: "2026-05-05",
  sourceUrl: real.sourceUrl,
  fixture: false,
  records: [],
  ...extra,
});
const record = {
  kind: "reported-debt",
  amount: 111.11,
  asOf: "2026-05-05",
  sourceUrl: real.sourceUrl,
  address: "Testupes iela 14, Rīga, LV-1004",
  reportAddress: "Testupes iela 14, Rīga, LV-1004",
};

test("place panel: listed, not listed, not attributable and no report", () => {
  const listed = historicalArrearsLines(
    history("listed", { records: [record] }),
  );
  assert.equal(listed.length, 1);
  assert.equal(nbsp(listed[0].headline), "111,11 €");
  assert.equal(
    listed[0].caption,
    "Ēkas ūdens parāds · vēsturisks Rīgas ūdens pārskats uz 05.05.2026",
  );

  const absent = historicalArrearsLines(history("not-listed"));
  assert.deepEqual(
    absent.map((line) => line.headline),
    ["Nav šajā pārskatā — nezināms, nevis 0 €"],
  );

  assert.equal(
    historicalArrearsLines(
      history("not-attributable", { reason: "ambiguous" }),
    )[0].id,
    "not-attributable",
  );
  assert.deepEqual(
    historicalArrearsLines(
      history("not-attributable", { reason: "outside-riga" }),
    ),
    [],
  );
  assert.deepEqual(historicalArrearsLines(null), []);
  assert.deepEqual(historicalArrearsLines(undefined), []);
});

test("place panel keeps a repayment balance separate and labels test data", () => {
  const repayment = {
    ...record,
    kind: "repayment-agreement",
    amount: 99.99,
    repaymentDelayed: true,
  };
  const lines = historicalArrearsLines(
    history("not-listed", { fixture: true, records: [repayment] }),
  );
  assert.deepEqual(
    lines.map((line) => line.id.split("-").slice(0, 2).join("-")),
    ["not-listed", "repayment-agreement"],
  );
  assert.ok(lines.every((line) => line.caption.endsWith("· TESTA DATI")));
});
