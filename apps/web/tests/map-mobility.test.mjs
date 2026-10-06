import { test } from "node:test";
import assert from "node:assert/strict";
import {
  isMobilityLayer,
  mobilityInspection,
  mobilitySummary,
  installTransitLayers,
} from "../lib/map-mobility.ts";

test("station details omit unknown facts, repeated operators and unsafe links", () => {
  const item = mobilityInspection({
    id: "node/1",
    title: "Operator",
    operator: "Operator",
    brand: "Operator",
    connectors: "CCS2 ×2 150 kW",
    access: "Klientiem",
    url: "javascript:alert(1)",
  }).items[0];
  assert.deepEqual(item.facts, [
    { label: "Savienojumi", value: "CCS2 ×2 150 kW" },
    { label: "Piekļuve", value: "Klientiem" },
  ]);
  assert.equal(item.url, undefined);
  assert.equal(isMobilityLayer("evCharging"), true);
  assert.equal(isMobilityLayer("__proto__"), false);
});

test("transit supports route paths and stops as independently clickable geometry", () => {
  const layers = [];
  installTransitLayers({
    getStyle: () => ({ layers: [{ id: "place-name", type: "symbol" }] }),
    addLayer: (layer, before) => layers.push({ layer, before }),
  });
  assert.equal(layers[0].before, "place-name");
  assert.deepEqual(
    layers.map((x) => x.layer.type),
    ["line", "circle", "symbol"],
  );
  assert.ok(layers.every((x) => x.layer.source === "publicTransport"));
  assert.ok(layers.slice(0, 2).every((x) => x.layer.minzoom === undefined));
  const info = mobilityInspection({
    id: "stop/a",
    title: "Pietura",
    routes: "Autobuss: 1, 2",
    url: "https://saraksti.lv/#stop/a",
  });
  assert.equal(info.items[0].facts[0].value, "Autobuss: 1, 2");
  assert.equal(info.items[0].url, "https://saraksti.lv/#stop/a");
});

test("counts describe snapshot locations, not real-time vehicles or sockets", () => {
  assert.equal(
    mobilitySummary({ routes: 2, stops: 12, count: 14 }),
    "2 maršruti · 12 pieturas",
  );
  assert.equal(mobilitySummary({ count: 5 }), "5 vietas Latvijā");
});
