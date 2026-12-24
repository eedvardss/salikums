import { test } from "node:test";
import assert from "node:assert/strict";
import {
  PARCEL_CARRIERS,
  PARCEL_SOURCE_OPTIONS,
  installParcelLockerLayers,
  isParcelLayer,
  parcelLayerIds,
  parcelLegend,
  parcelLockerInspection,
  parcelSummary,
} from "../lib/map-parcel-lockers.ts";

test("popup uses Latvian labels and omits unknown facts", () => {
  const item = parcelLockerInspection({
    id: "venipak:1067",
    carrier: "venipak",
    title: "Ādažu TC Testcentrs Testkosmētika Venipak Pickup punkts",
    locationType: "pickupPoint",
    address: "Upesparauga iela 13",
    postalCode: "LV-2164",
    city: "Ādaži",
    hours: "P–S 9:00–21:00 · Sv 10:00–19:00",
  }).items[0];
  assert.deepEqual(item.facts, [
    { label: "Pārvadātājs", value: "Venipak" },
    { label: "Veids", value: "Saņemšanas punkts (ar personālu)" },
    { label: "Adrese", value: "Upesparauga iela 13, LV-2164 Ādaži" },
    { label: "Darba laiks", value: "P–S 9:00–21:00 · Sv 10:00–19:00" },
    { label: "Avots", value: "Venipak publiskā atrašanās vietu plūsma" },
  ]);
  assert.equal(item.url, "https://www.venipak.lv/");
});

test("partner lockers in the Latvijas Pasts list are labelled as such", () => {
  const item = parcelLockerInspection({
    id: "latvijasPasts:LVUGC1",
    carrier: "latvijasPasts",
    title: "Rīga Dzelzavas 78 Paraugveikals (Unisend)",
    locationType: "locker",
    owner: "Unisend",
    placement: "ārpusē",
  }).items[0];
  assert.deepEqual(
    item.facts.map((fact) => fact.label),
    ["Pārvadātājs", "Veids", "Pakomāta tīkls", "Novietojums", "Avots"],
  );
  assert.equal(item.facts[2].value, "Unisend · Latvijas Pasta partneris");
});

test("an unknown carrier gets no link and no invented attribution", () => {
  const item = parcelLockerInspection({
    id: "x",
    carrier: "__proto__",
    title: "",
  }).items[0];
  assert.equal(item.url, undefined);
  assert.equal(item.title, "Pakomāts");
  assert.deepEqual(item.facts, []);
  assert.equal(isParcelLayer("parcelLockers"), true);
  assert.equal(isParcelLayer("__proto__"), false);
  assert.deepEqual(parcelLayerIds("evCharging"), []);
});

test("summary and legend keep missing carriers unknown, not zero", () => {
  const metadata = {
    count: 3,
    builtAt: "2026-10-09T10:00:00Z",
    kinds: { locker: 2, pickupPoint: 1, postOffice: 0 },
    carriers: {
      omniva: {
        label: "Omniva",
        count: 2,
        kinds: { locker: 2 },
        status: "ok",
        source: { url: "", website: "", fetchedAt: "" },
      },
    },
  };
  assert.equal(parcelSummary(metadata), "2 pakomāti · 1 saņemšanas punkts");
  const legend = parcelLegend(metadata);
  assert.equal(legend.length, Object.keys(PARCEL_CARRIERS).length);
  assert.equal(legend[0].count, 2);
  assert.equal(legend[1].count, undefined);
  assert.equal(parcelSummary(undefined), "");
  const many = { ...metadata, kinds: { locker: 1391, pickupPoint: 11 } };
  assert.equal(parcelSummary(many), "1391 pakomāts · 11 saņemšanas punkti");
});

test("carrier colours are distinct and every marker layer starts hidden", () => {
  const colors = Object.values(PARCEL_CARRIERS).map((c) => c.color);
  const letters = Object.values(PARCEL_CARRIERS).map((c) => c.letter);
  assert.equal(new Set(colors).size, colors.length);
  assert.equal(new Set(letters).size, letters.length);
  const layers = [];
  installParcelLockerLayers(
    { addLayer: (layer) => layers.push(layer) },
    "parcelLockers",
  );
  assert.deepEqual(
    layers.map((layer) => layer.id),
    parcelLayerIds("parcelLockers"),
  );
  assert.ok(layers.every((layer) => layer.layout.visibility === "none"));
  assert.equal(PARCEL_SOURCE_OPTIONS.cluster, true);
});
