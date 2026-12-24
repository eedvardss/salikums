import { test } from "node:test";
import assert from "node:assert/strict";
import {
  isRuralLayer,
  parseDeclaredFields,
  parseFieldBlocks,
  parseMelioration,
  RURAL_LAYERS,
} from "../lib/map-rural.ts";

test("declared fields show the crop and area, not clients or raw codes", () => {
  const result = parseDeclaredFields({
    features: [
      {
        properties: {
          OBJECTID: "8047820",
          PERIOD_CODE: "2026",
          PARCEL_ID: "18578356",
          PRODUCT_CODE: "112",
          PRODUCT_DESCRIPTION: "Kvieši, ziemas",
          AID_FORMS: "ISIP, EKO1",
          AREA_DECLARED: "6,45",
          DATA_CHANGED_DATE: "23.09.2026 04:58:37",
        },
      },
    ],
  });
  const item = result.items[0];
  assert.equal(item.title, "Deklarētais lauks");
  assert.deepEqual(
    item.facts.map((fact) => fact.label),
    [
      "Kultūra",
      "Pieteiktā platība",
      "Pieteikuma gads",
      "Atbalsta veidi (LAD apzīmējumi)",
      "Dati mainīti",
    ],
  );
  assert.equal(item.facts[1].value.replace(/\s/g, " "), "6,45 ha");
  assert.equal(item.facts[4].value, "23.09.2026");
  assert.ok(!JSON.stringify(item).includes("18578356"));
});

test("field blocks and melioration objects get names, areas and lengths", () => {
  const block = parseFieldBlocks({
    features: [
      {
        properties: {
          BLOCK_NUMBER: "48288-26742",
          BLOCK_AREA: "6,4464",
          VALID_FROM: "31.07.2023 14:47:15",
        },
      },
    ],
  }).items[0];
  assert.deepEqual(
    block.facts.map((f) => f.label),
    ["Bloka numurs", "Platība", "Spēkā no"],
  );
  assert.equal(block.facts[1].value, "6,45 ha");

  const melioration = parseMelioration({
    features: [
      {
        id: "zmni_drain_system.229398",
        properties: {
          objectid: 229398,
          code: "3853222",
          mapleaf: "Platones",
          description: null,
          shape_area: 14759.58,
        },
      },
      {
        id: "zmni_ditches.77",
        properties: {
          objectid: 77,
          exploitationyear: 1978,
          shape_length: 312.4,
        },
      },
    ],
  });
  assert.equal(melioration.items[0].title, "Nosusināšanas sistēma");
  assert.equal(melioration.items[0].facts.at(-1).value, "1,5 ha");
  assert.equal(melioration.items[1].title, "Grāvis");
  assert.deepEqual(
    melioration.items[1].facts.map((f) => f.label),
    ["Nodots ekspluatācijā", "Garums"],
  );
});

test("malformed source answers are rejected and layers are catalogued", () => {
  assert.throws(() => parseFieldBlocks({}), /Nederīga/);
  assert.equal(isRuralLayer("melioration"), true);
  assert.equal(isRuralLayer("zoning"), false);
  // The LAD services draw nothing coarser than zoom 14; the server renders overviews down to 11.
  assert.equal(RURAL_LAYERS.declaredFields.minzoom, 11);
  assert.equal(RURAL_LAYERS.fieldBlocks.minzoom, 11);
  assert.match(RURAL_LAYERS.reliefLatvia.attribution, /CC BY 4\.0/);
});
