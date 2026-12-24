import { test } from "node:test";
import assert from "node:assert/strict";
import {
  vectorLayers,
  installVectorLayers,
} from "../lib/map-vector-overlays.ts";

const snapshot = {
  complete: true,
  available: true,
  tiles: ["/api/v1/map/nature/vector/abcdef0123456789/{z}/{x}/{y}.mvt"],
  minzoom: 4,
  maxzoom: 16,
  bounds: [20.8, 55.5, 28.4, 58.2],
};

test("only completed locally prepared layers replace source fallbacks", () => {
  const raw = {
    layers: {
      zoning: { ...snapshot, sourceLayer: "zoning" },
      restrictions: { ...snapshot, available: false },
    },
  };
  assert.deepEqual(
    vectorLayers(raw, ["zoning", "restrictions"]).map((l) => l.id),
    ["zoning"],
  );
  assert.equal(
    vectorLayers(
      { ...snapshot, layers: [{ id: "notableTrees", complete: false }] },
      ["notableTrees"],
    ).length,
    0,
  );
  assert.equal(
    vectorLayers(
      {
        ...snapshot,
        layers: [
          {
            id: "notableTrees",
            tiles: ["https://unexpected.test/{z}/{x}/{y}"],
          },
        ],
      },
      ["notableTrees"],
    ).length,
    0,
  );
});

test("bundled source uses one tile request stream and independent layer visibility", () => {
  const layers = vectorLayers(
    { ...snapshot, layers: [{ id: "notableTrees" }, { id: "protectedAreas" }] },
    ["notableTrees", "protectedAreas"],
  );
  const sources = new Map(),
    displays = new Map(),
    visibility = new Map();
  const map = {
    getSource: (id) => sources.get(id),
    addSource: (id, config) => sources.set(id, config),
    getLayer: (id) =>
      displays.get(id) ??
      (["parcels", "notableTrees", "protectedAreas"].includes(id)
        ? {}
        : undefined),
    addLayer: (layer) =>
      displays.set(layer.id, { ...layer, sourceLayer: layer["source-layer"] }),
    setLayoutProperty: (id, _, value) => visibility.set(id, value),
  };
  const installed = installVectorLayers(
    map,
    layers,
    { notableTrees: true },
    "test",
  );
  assert.equal(sources.size, 1);
  assert.deepEqual(installed, ["notableTrees", "protectedAreas"]);
  assert.equal(
    displays.get("notableTrees-vector-point").layout.visibility,
    "visible",
  );
  assert.equal(
    displays.get("protectedAreas-vector-fill").layout.visibility,
    "none",
  );
  assert.equal(visibility.get("notableTrees"), "none");
  assert.equal(
    displays.get("notableTrees-vector-point")["source-layer"],
    "notableTrees",
  );
});

test("rejects malformed bounds and scales without taking down valid sibling layers", () => {
  const layers = [
    { id: "a", ...snapshot, bounds: [28, 55, 20, 58] },
    { id: "b", ...snapshot, maxzoom: 30 },
    { id: "c", ...snapshot },
  ];
  assert.deepEqual(
    vectorLayers({ layers }, ["a", "b", "c"]).map((layer) => layer.id),
    ["c"],
  );
});

test("generation refresh updates a stable bundled source and credits every provider", () => {
  const sources = new Map(),
    displays = new Map();
  let tileChanges = 0;
  const map = {
    getSource: (id) => sources.get(id),
    addSource: (id, config) =>
      sources.set(id, {
        config,
        serialize: () => config,
        setTiles: (tiles) => {
          config.tiles = tiles;
          tileChanges++;
        },
      }),
    getLayer: (id) => displays.get(id) ?? (id === "parcels" ? {} : undefined),
    addLayer: (layer) =>
      displays.set(layer.id, { ...layer, sourceLayer: layer["source-layer"] }),
    setLayoutProperty: () => {},
    removeLayer: (id) => displays.delete(id),
  };
  const layers = vectorLayers(
    {
      ...snapshot,
      layers: [
        { id: "a", attribution: "Provider A" },
        { id: "b", attribution: "Provider B" },
      ],
    },
    ["a", "b"],
  );
  installVectorLayers(map, layers, {}, "source");
  const changed = layers.toReversed().map((layer) => ({
    ...layer,
    tiles: layer.tiles.map((url) =>
      url.replace("abcdef0123456789", "1111111111111111"),
    ),
  }));
  installVectorLayers(map, changed, {}, "source");
  assert.equal(sources.size, 1);
  assert.equal(tileChanges, 1);
  assert.equal(
    sources.values().next().value.config.attribution,
    "Provider A | Provider B",
  );
  assert.equal(displays.size, 6);
  installVectorLayers(map, changed, {}, "source", true);
  assert.equal(
    tileChanges,
    2,
    "failed tiles are retried even with an unchanged generation",
  );
});

test("coverage changes recreate dependent layers and the source with new bounds", () => {
  const sources = new Map(),
    displays = new Map(),
    removed = [];
  const map = {
    getSource: (id) => sources.get(id),
    addSource: (id, config) => sources.set(id, { serialize: () => config }),
    removeSource: (id) => {
      assert.ok([...displays.values()].every((layer) => layer.source !== id));
      removed.push(id);
      sources.delete(id);
    },
    getStyle: () => ({ layers: [...displays.values()] }),
    getLayer: (id) => displays.get(id) ?? (id === "parcels" ? {} : undefined),
    addLayer: (layer) =>
      displays.set(layer.id, { ...layer, sourceLayer: layer["source-layer"] }),
    removeLayer: (id) => displays.delete(id),
    setLayoutProperty: () => {},
  };
  const layers = vectorLayers(
    { ...snapshot, layers: [{ id: "noiseAirport" }] },
    ["noiseAirport"],
  );
  installVectorLayers(map, layers, { noiseAirport: true }, "source");
  const expanded = layers.map((layer) => ({
    ...layer,
    bounds: [20, 55, 29, 59],
    attribution: "Updated source",
  }));
  installVectorLayers(map, expanded, { noiseAirport: true }, "source");
  assert.equal(removed.length, 1);
  assert.deepEqual(
    sources.values().next().value.serialize().bounds,
    [20, 55, 29, 59],
  );
  assert.equal(displays.size, 3);
  assert.ok(
    [...displays.values()].every(
      (layer) => layer.layout.visibility === "visible",
    ),
  );
});
