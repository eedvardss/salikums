import { test } from "node:test";
import assert from "node:assert/strict";
import {
  objectCore,
  objectExtra,
  parsePropertyDeals,
  partyLabel,
  priceM2Text,
} from "../lib/map-property-deals.ts";

function body(overrides = {}) {
  return {
    kind: "building",
    reference: "01000890267001",
    unit: null,
    count: 1,
    limited: false,
    deals: [
      {
        id: "1305900",
        date: "2026-06-17",
        amount: 86000,
        address: "Ārpasaku iela 24 - 1, Rīga, LV-1006",
        kind: "apartment",
        propertyType: "Dzīvoklis",
        objectCount: 1,
        composition: null,
        priceM2: 1686.27,
        objects: [
          {
            type: "Dzīvoklis",
            areaM2: 51,
            reference: "01000890267001001",
            label: "Dz. 1",
            rooms: 2,
            floor: "1",
            land: { share: "34/297", areaM2: 96.62 },
          },
        ],
        seller: {
          count: 1,
          type: "Fiziskā persona",
          kinds: [{ label: "LR pilsonis", count: 1 }],
        },
        buyer: {
          count: 2,
          type: "Fiziskās personas",
          kinds: [{ label: "ārvalstnieks", count: 2 }],
        },
      },
    ],
    units: [{ reference: "01000890267001001", label: "Dz. 1", count: 1 }],
    summary: {
      basis: "flats",
      recent: { from: "2023-10-09", count: 1, medianPriceM2: null },
      all: { count: 1, medianPriceM2: null },
    },
    source: {
      importedAt: "2026-10-09T19:58:30Z",
      datasets: [
        {
          name: "Darījumi ar telpu grupām",
          url: "https://data.gov.lv/dati/dataset/darijumi-ar-telpu-grupam",
          modifiedAt: "2026-09-10T08:23:34",
          from: "2016-01-01",
          to: "2026-08-27",
        },
      ],
    },
    ...overrides,
  };
}

test("deal parser keeps identity, objects and dataset attribution", () => {
  const data = parsePropertyDeals(body(), "building", "01000890267001");
  assert.equal(data.deals[0].objects[0].label, "Dz. 1");
  assert.equal(data.source.datasets[0].name, "Darījumi ar telpu grupām");
  assert.throws(() => parsePropertyDeals(body(), "parcel", "01000890267001"));
  assert.throws(() => parsePropertyDeals(body(), "building", "01000890267002"));
});

test("deal parser never links outside data.gov.lv datasets", () => {
  const unsafe = body();
  unsafe.source.datasets[0].url = "javascript:alert(1)";
  const data = parsePropertyDeals(unsafe, "building", "01000890267001");
  assert.match(
    data.source.datasets[0].url,
    /^https:\/\/data\.gov\.lv\/dati\/dataset\//,
  );
});

test("party and object labels are compact and type-only", () => {
  const [deal] = parsePropertyDeals(body(), "building", "01000890267001").deals;
  assert.equal(partyLabel(deal.seller), "Fiziskā persona · LR pilsonis");
  assert.equal(partyLabel(deal.buyer), "Fiziskās personas · 2 × ārvalstnieks");
  assert.equal(partyLabel(null), "nav norādīts");
  assert.equal(objectCore(deal.objects[0]), "51 m² · 2 ist. · 1. stāvs");
  assert.equal(objectExtra(deal.objects[0]), "zeme 34/297, 96,6 m²");
  assert.equal(
    priceM2Text(deal.priceM2),
    `${new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 0 }).format(1686)} €/m²`,
  );
});
