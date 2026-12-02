import { test } from "node:test";
import assert from "node:assert/strict";
import {
  floorLabel,
  ownerLabel,
  ownerSummary,
  parseCadastralDetails,
  personLabel,
  premisesLabel,
  wearLabel,
} from "../lib/map-cadastral-details.ts";

test("wear groups explain the regulation's range in words", () => {
  assert.equal(
    wearLabel({ wearGroup: "V4" }),
    "V4 · 53–84 % · neapmierinošā tehniskā stāvoklī",
  );
  assert.equal(wearLabel({ wearPercent: 40 }), "40 %");
  assert.equal(wearLabel({ wearGroup: "V9" }), "");
});

test("owner types are labels only and unknown values are dropped", () => {
  assert.equal(
    ownerLabel([
      ["Īpašnieks", "fiziska persona"],
      ["Īpašnieks", "juridiska persona"],
      ["Tiesiskais valdītājs", "Jānis Paraudziņš"],
    ]),
    "Īpašnieks: fiziska persona, juridiska persona",
  );
  assert.equal(personLabel("fiziska persona", 7), "fiziskas personas");
  assert.equal(floorLabel(-1), "-1. stāvs (pazemes)");
  assert.equal(premisesLabel(21), "21 telpa");
  assert.equal(premisesLabel(11), "11 telpas");
});

test("details response is identity-checked and sanitised", () => {
  const body = {
    kind: "building",
    reference: "01000890267001",
    municipality: "Rīga",
    building: { wearGroup: "V4", areas: { useful: 445.5, bogus: 1 } },
    premiseGroups: [{ reference: "01000890267001002", floor: 1, areaM2: 68.6 }],
    ownership: {
      properties: [],
      flats: [
        {
          kind: "Dzīvokļa īpašums",
          count: 8,
          persons: { "fiziska persona": 8, "Vārds Uzvārds": 1 },
        },
      ],
      building: [],
    },
    marks: [],
    composition: null,
    tax: { reason: "divided", rules: "https://evil.example/" },
    sources: [],
    unavailable: [],
  };
  const parsed = parseCadastralDetails(body, "building", "01000890267001");
  assert.deepEqual(parsed.building.areas, { useful: 445.5 });
  assert.deepEqual(parsed.ownership.flats[0].persons, { "fiziska persona": 8 });
  assert.equal(parsed.tax.rules, "");
  assert.throws(() =>
    parseCadastralDetails(body, "building", "01000890267002"),
  );
});

test("the header summarises owner types without names or numbers", () => {
  const base = {
    kind: "parcel",
    ownership: {
      properties: [
        {
          reference: "01",
          kind: "Zemes un būvju īpašums",
          division: "",
          owners: [["Īpašnieks", "fiziska persona"]],
        },
      ],
      flats: [],
      building: [],
    },
  };
  assert.equal(ownerSummary(base), "Īpašnieks: fiziska persona");
  assert.equal(
    ownerSummary({
      ...base,
      ownership: {
        properties: [],
        flats: [
          {
            kind: "Dzīvokļa īpašums",
            count: 8,
            persons: { "fiziska persona": 8 },
            mixed: 0,
            unknown: 0,
          },
        ],
        building: [],
      },
    }),
    "Dzīvokļu īpašnieki: fiziskas personas 8",
  );
  assert.equal(ownerSummary(undefined), "");
});
