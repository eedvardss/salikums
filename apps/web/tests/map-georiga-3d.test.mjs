import test from "node:test";
import assert from "node:assert/strict";
import { validateStyleMin } from "@maplibre/maplibre-gl-style-spec";
import {
  buildingsStatus,
  contourLayerSpecs,
  elevationFact,
  LOD1_PAINT,
  lod1Facts,
  lod2Facts,
  normalizeManifest,
  parseBuildingModel,
} from "../lib/map-georiga-3d.ts";

const riga = [23.93, 56.85, 24.33, 57.09];

test("building model comes from the URL and defaults to the base map's own", () => {
  assert.equal(parseBuildingModel("lod2"), "lod2");
  assert.equal(parseBuildingModel("lod1"), "lod1");
  assert.equal(parseBuildingModel("LOD3"), "auto");
  assert.equal(parseBuildingModel(null), "auto");
});

test("manifest accepts only local tiles and valid boxes", () => {
  const manifest = normalizeManifest({
    attribution: "© GEO RĪGA · CC BY 4.0",
    lod2: {
      available: true,
      bounds: riga,
      tileset: "/api/v1/map/georiga-3d/lod2/abc/tileset.json",
      coverage: [[24, 56.9, 24.1, 56.95], [1, 2, 0, 0], "x"],
    },
    lod1: {
      available: true,
      bounds: riga,
      tiles: ["https://elsewhere.example/{z}/{x}/{y}.mvt"],
    },
    dtm: { available: true, bounds: [24, 57, 23, 56] },
  });
  assert.equal(manifest.lod2.available, true);
  assert.deepEqual(manifest.lod2.coverage, [[24, 56.9, 24.1, 56.95]]);
  assert.equal(manifest.lod1.available, false);
  assert.equal(manifest.dtm.available, false);
  assert.equal(normalizeManifest(null).lod2.available, false);
});

test("status distinguishes missing data, zoom and areas outside Rīga", () => {
  const part = {
    available: true,
    bounds: riga,
    coverage: [[24, 56.9, 24.2, 57]],
  };
  assert.equal(buildingsStatus(undefined, riga, 16, 14), "loading");
  assert.equal(buildingsStatus({ available: false }, riga, 16, 14), "missing");
  assert.equal(
    buildingsStatus(part, [24.05, 56.95, 24.06, 56.96], 12, 14),
    "zoom",
  );
  assert.equal(
    buildingsStatus(part, [24.05, 56.95, 24.06, 56.96], 16, 14),
    "ready",
  );
  assert.equal(
    buildingsStatus(part, [25.5, 57.3, 25.6, 57.4], 16, 14),
    "outside",
  );
});

test("popup facts use Latvian labels and skip unknown values", () => {
  const facts = lod2Facts({
    id: "vecpilseta-239",
    area: "Vecpilsēta",
    objectId: 239,
    height: 8.94,
    roofMean: 5,
    top: 15.3,
    base: 6.4,
    footprintArea: 114,
    source: { label: "x", url: "y" },
  });
  const byLabel = Object.fromEntries(facts.map((f) => [f.label, f.value]));
  assert.equal(byLabel["Augstums"], "8,9 m");
  assert.equal(byLabel["Pamatnes laukums"], "114 m²");
  assert.equal(byLabel["Objekta ID"], "Vecpilsēta · 239");
  const lod1 = lod1Facts({ height: 21.6, base: null, objectid: 7 });
  assert.deepEqual(
    lod1.map((f) => f.label),
    ["Augstums", "Objekta ID"],
  );
  assert.deepEqual(elevationFact(null), []);
  assert.equal(elevationFact(7.42)[0].value, "7,4 m (LAS-2000.5)");
});

test("contour and LOD1 layers are valid MapLibre style", () => {
  const style = {
    version: 8,
    glyphs: "/fonts/{fontstack}/{range}.pbf",
    sources: {
      contours: { type: "vector", tiles: ["/c/{z}/{x}/{y}.mvt"] },
      lod1: { type: "vector", tiles: ["/l/{z}/{x}/{y}.mvt"] },
    },
    layers: [
      ...contourLayerSpecs("contours"),
      {
        id: "lod1",
        type: "fill-extrusion",
        source: "lod1",
        "source-layer": "georigaLod1",
        paint: LOD1_PAINT,
      },
    ],
  };
  assert.deepEqual(validateStyleMin(style), []);
});
