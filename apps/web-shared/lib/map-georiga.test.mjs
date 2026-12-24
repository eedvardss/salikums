import assert from "node:assert/strict";
import test from "node:test";
import {
  GEORIGA_KINDS,
  GEORIGA_LAYERS,
  georigaNoiseSelection,
  officialLink,
  parseGeorigaInspection,
  parseRigaPropertyFacts,
  selectGeorigaNoise,
} from "./map-georiga.ts";

test("every GEO RĪGA layer is a local vector layer with attribution", () => {
  for (const kind of GEORIGA_KINDS) {
    const layer = GEORIGA_LAYERS[kind];
    assert.equal(layer.type, "vector");
    assert.equal(layer.attribution, "© GEO RĪGA · CC BY 4.0");
    assert.match(layer.sourceUrl, /^https:\/\/georiga\.eu\/atvertie-dati\//);
  }
});

test("noise variants are exclusive and leave other layers alone", () => {
  const next = selectGeorigaNoise(
    { rigaNoise2021Day: true, noiseRiga: true },
    "rigaNoise2018Night",
  );
  assert.equal(next.rigaNoise2021Day, false);
  assert.equal(next.rigaNoise2018Night, true);
  assert.equal(next.noiseRiga, true);
  assert.deepEqual(georigaNoiseSelection(next), {
    enabled: true,
    kind: "rigaNoise2018Night",
  });
  assert.equal(georigaNoiseSelection({}).enabled, false);
});

test("only allowlisted https links survive", () => {
  assert.equal(
    officialLink("https://geolatvija.lv/geo/tapis#document_22161"),
    "https://geolatvija.lv/geo/tapis#document_22161",
  );
  assert.equal(officialLink("https://georiga.lv/vt_images/x.jpg"), undefined);
  assert.equal(officialLink("javascript:alert(1)"), undefined);
});

test("inspection drops empty facts and unsafe urls", () => {
  const parsed = parseGeorigaInspection({
    items: [
      {
        id: "1",
        title: "Ozols",
        facts: [
          { label: "Suga", value: "Ozols" },
          { label: "Tukšs", value: "" },
          { value: "bez nosaukuma" },
        ],
        url: "https://example.com",
      },
    ],
    limited: true,
  });
  assert.deepEqual(parsed, {
    items: [
      { id: "1", title: "Ozols", facts: [{ label: "Suga", value: "Ozols" }] },
    ],
    limited: true,
  });
  assert.throws(() => parseGeorigaInspection({ items: "x" }));
});

test("property facts must answer for the requested designation", () => {
  const body = {
    designation: "01000190022",
    available: true,
    groups: [
      {
        kind: "rigaMunicipalLand",
        label: "Rīgas pašvaldības zeme",
        items: [{ id: "a", title: "x", facts: [] }],
        source: {
          url: "https://georiga.eu/atvertie-dati/rigas-pasvaldibas-zemes/",
          publishedAt: "2026-09-27T09:19:44",
        },
      },
    ],
  };
  const parsed = parseRigaPropertyFacts(body, "01000190022");
  assert.equal(parsed.groups[0].source.url, body.groups[0].source.url);
  assert.throws(() => parseRigaPropertyFacts(body, "01000190023"));
});
