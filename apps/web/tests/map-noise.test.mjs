import { test } from "node:test";
import assert from "node:assert/strict";
import {
  NOISE_PERIODS,
  RIGA_NOISE_SOURCES,
  RIGA_NOISE_KINDS,
  rigaNoiseLayer,
  rigaNoiseSelection,
  selectRigaNoise,
} from "../lib/map-noise.ts";
import {
  MAP_ENVIRONMENT,
  inspectEnvironment,
  parseEnvironmentInspection,
} from "../lib/map-environment.ts";

test("changing noise source or period leaves exactly one Riga contour and preserves unrelated layers", () => {
  const initial = {
    noiseRiga: true,
    noiseRigaNight: true,
    noiseRail: true,
    zoning: true,
  };
  for (const { id: source } of RIGA_NOISE_SOURCES) {
    for (const { id: period } of NOISE_PERIODS) {
      const next = selectRigaNoise(initial, source, period);
      assert.deepEqual(
        RIGA_NOISE_KINDS.filter((kind) => next[kind]),
        [rigaNoiseLayer(source, period)],
      );
      assert.equal(next.noiseRail, true);
      assert.equal(next.zoning, true);
      assert.deepEqual(rigaNoiseSelection(next), {
        enabled: true,
        source,
        period,
      });
    }
  }
  assert.deepEqual(initial, {
    noiseRiga: true,
    noiseRigaNight: true,
    noiseRail: true,
    zoning: true,
  });
  const disabled = selectRigaNoise(initial, "all", "day", false);
  assert.equal(
    RIGA_NOISE_KINDS.some((kind) => disabled[kind]),
    false,
  );
  assert.equal(disabled.noiseRail, true);
  assert.deepEqual(rigaNoiseSelection({}), {
    enabled: false,
    source: "all",
    period: "day",
  });
});

test("every period/source selection points inspection and raster at its verified public contour", async (t) => {
  let called;
  t.mock.method(globalThis, "fetch", async (url, options) => {
    called = { url: new URL(url, "http://localhost"), options };
    return { ok: true, json: async () => ({ features: [] }) };
  });
  const signal = new AbortController().signal;
  for (const { id: source } of RIGA_NOISE_SOURCES) {
    for (const { id: period } of NOISE_PERIODS) {
      const kind = rigaNoiseLayer(source, period);
      const layer = MAP_ENVIRONMENT[kind];
      await inspectEnvironment(kind, 24.1, 56.96, signal);
      // Layer ids per source/period are fixed server-side (atlas.maps.context.gateway).
      assert.equal(called.url.pathname, `/api/v1/map/gateway/${kind}/info`);
      assert.equal(layer.legendUrl, `/api/v1/map/gateway/${kind}/legend.png`);
      assert.equal(called.options.signal, signal);
      assert.match(layer.tileUrl, new RegExp(`/context/${kind}/`));
      assert.match(layer.description, /2021/);
      assert.ok(
        layer.bounds[0] < layer.bounds[2] && layer.bounds[1] < layer.bounds[3],
      );
    }
  }
  for (const [kind, year] of [
    ["noiseRailNight", "2021"],
    ["noiseAirportNight", "2022"],
  ]) {
    await inspectEnvironment(kind, 24, 56.95, signal);
    assert.equal(called.url.pathname, `/api/v1/map/gateway/${kind}/info`);
    assert.match(MAP_ENVIRONMENT[kind].description, new RegExp(year));
  }
});

test("a blank noise response stays empty; provider failures cannot turn into a quiet/safe claim", async (t) => {
  assert.deepEqual(
    parseEnvironmentInspection("noiseRigaRoadNight", { features: [] }),
    { items: [], limited: false },
  );
  assert.throws(() =>
    parseEnvironmentInspection("noiseRigaIndustry", {
      error: "provider unavailable",
    }),
  );
  const result = parseEnvironmentInspection("noiseRigaIndustryNight", {
    features: [
      {
        properties: {
          category: "Lnight4044",
          measuretime_beginposition: "Null",
          measuretime_endposition: "Null",
        },
      },
    ],
  });
  assert.deepEqual(result.items[0].facts, [
    { label: "Trokšņa kategorija", value: "Lnight4044" },
  ]);
  t.mock.method(globalThis, "fetch", async () => ({ ok: false }));
  await assert.rejects(
    inspectEnvironment(
      "noiseRigaRoad",
      24.1,
      56.96,
      new AbortController().signal,
    ),
    /nav pieejami/,
  );
});
