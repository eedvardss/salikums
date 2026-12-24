import { test } from "node:test";
import assert from "node:assert/strict";
import {
  buildingFacts,
  buildingUseLabel,
  buildingConditionLabel,
} from "../lib/map-property.ts";

test("observed VZD building code becomes a readable Latvian fact", () => {
  assert.deepEqual(
    buildingFacts({
      currentuse: "moreThanTwoDwellings",
      numberofbuildingunits: 9,
    }),
    [
      { label: "Lietojums", value: "Daudzdzīvokļu ēka" },
      { label: "Ēkas vienības (INSPIRE)", value: "9" },
    ],
  );
  assert.equal(buildingConditionLabel("functional"), "Funkcionē");
  assert.equal(buildingConditionLabel("underConstruction"), "Tiek būvēta");
});

test("official code references are recognised without translating unrelated URLs", () => {
  assert.equal(
    buildingUseLabel(
      "https://inspire.ec.europa.eu/codelist/CurrentUseValue/office",
    ),
    "Biroji",
  );
  assert.equal(
    buildingConditionLabel(
      "http://inspire.ec.europa.eu/codelist/ConditionOfConstructionValue/ruin",
    ),
    "Drupas",
  );
  const unrelated = "https://example.com/functional";
  assert.equal(buildingConditionLabel(unrelated), `Avota kods: ${unrelated}`);
  assert.equal(
    buildingUseLabel("providerSpecificUse"),
    "Avota kods: providerSpecificUse",
  );
  assert.equal(buildingUseLabel("toString"), "Avota kods: toString");
});

test("missing facts and nested WFS objects never become invented WMS values", () => {
  assert.deepEqual(buildingFacts({}), []);
  assert.deepEqual(
    buildingFacts({
      currentuse: { href: "office" },
      conditionofconstr: null,
      numberofbuildingunits: null,
      heightaboveground: null,
      heightaboveground_uom: "m",
    }),
    [],
  );
  assert.equal(buildingUseLabel("  "), null);
});

test("zero building units stays zero while invalid or fractional counts are omitted", () => {
  for (const value of [0, "0"]) {
    assert.deepEqual(buildingFacts({ numberofbuildingunits: value }), [
      { label: "Ēkas vienības (INSPIRE)", value: "0" },
    ]);
  }
  for (const value of [
    null,
    undefined,
    "",
    " ",
    false,
    -1,
    2.5,
    "9 units",
    NaN,
    Infinity,
  ])
    assert.deepEqual(buildingFacts({ numberofbuildingunits: value }), []);
});

test("height requires a number and explicit supported unit, independently of CRS", () => {
  assert.deepEqual(buildingFacts({ heightaboveground: 12.5 }), []);
  assert.deepEqual(
    buildingFacts({ heightaboveground: 12.5, heightaboveground_uom: "ft" }),
    [],
  );
  assert.deepEqual(
    buildingFacts({ heightaboveground: 12.5, heightaboveground_uom: "m" }),
    [{ label: "Augstums virs zemes", value: "12,5 m" }],
  );
  assert.deepEqual(
    buildingFacts({ heightaboveground: 0, heightaboveground_uom: "m" }),
    [{ label: "Augstums virs zemes", value: "0 m" }],
  );
  assert.deepEqual(
    buildingFacts({ heightaboveground: "", heightaboveground_uom: "m" }),
    [],
  );
});

test("all counts include explicit zero but omit missing and invalid values", () => {
  assert.deepEqual(
    buildingFacts({
      numberoffloorsaboveground: 5,
      numberofdwellings: "7",
      numberofbuildingunits: 9,
      dateofconstruction: "1901-01-01T00:00:00Z",
    }),
    [
      { label: "Virszemes stāvi", value: "5" },
      { label: "Dzīvokļi", value: "7" },
      { label: "Ēkas vienības (INSPIRE)", value: "9" },
      { label: "Būvniecības gads", value: "1901" },
    ],
  );
  assert.deepEqual(
    buildingFacts({ numberoffloorsaboveground: 0, numberofdwellings: "0" }),
    [
      { label: "Virszemes stāvi", value: "0" },
      { label: "Dzīvokļi", value: "0" },
    ],
  );
  assert.deepEqual(
    buildingFacts({ numberoffloorsaboveground: null, numberofdwellings: "" }),
    [],
  );
  assert.deepEqual(
    buildingFacts({ numberoffloorsaboveground: -1, numberofdwellings: 2.5 }),
    [],
  );
});

test("construction year preserves source precision and rejects malformed dates", () => {
  for (const date of [
    1901,
    "1901",
    "1901-02",
    "1901-02-28",
    "1901-01-01T00:00:00+02:00",
  ])
    assert.deepEqual(buildingFacts({ dateofconstruction: date }), [
      { label: "Būvniecības gads", value: "1901" },
    ]);
  assert.deepEqual(buildingFacts({ dateofconstruction: "2000-02-29" }), [
    { label: "Būvniecības gads", value: "2000" },
  ]);
  for (const date of [
    null,
    undefined,
    "",
    "0000",
    0,
    false,
    "1901x",
    "1901-13-01",
    "1901-02-29",
    "1900-02-29",
    "1901-00-10",
    "1901-04-31",
    "1901-01-01T25:00:00Z",
    {},
  ])
    assert.deepEqual(buildingFacts({ dateofconstruction: date }), []);
});
