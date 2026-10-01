import { test } from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
registerHooks({
  resolve(specifier, context, next) {
    return next(
      specifier === "./map-vector-overlays" ? specifier + ".ts" : specifier,
      context,
    );
  },
});
const { summaryLayers, installVectorSummaries } =
  await import("../lib/map-vector-summaries.ts");
const entry = (kind, extra = {}) => ({
  complete: true,
  available: true,
  sourceLayer: `${kind}_summary`,
  tiles: [`/api/v1/map/vector-summaries/${kind}/g1/{z}/{x}/{y}.mvt`],
  minzoom: 4,
  maxzoom: 10,
  displayMaxzoom: 11,
  replaceNativePointsBelow: 11,
  bounds: [21, 56, 28, 58],
  attribution: "Verified provider",
  ...extra,
});
function mapMock(fail = () => false) {
  const sources = new Map(),
    layers = new Map();
  let changes = 0,
    added = 0;
  return {
    sources,
    layers,
    get changes() {
      return changes;
    },
    get added() {
      return added;
    },
    getSource: (id) => sources.get(id),
    getLayer: (id) => layers.get(id),
    addSource(id, config) {
      if (fail(id)) throw Error("failed");
      added++;
      sources.set(id, {
        serialize: () => config,
        setTiles(tiles) {
          config.tiles = tiles;
          changes++;
        },
      });
    },
    removeSource(id) {
      assert.ok([...layers.values()].every((l) => l.source !== id));
      sources.delete(id);
    },
    addLayer(layer) {
      layers.set(layer.id, { ...layer, sourceLayer: layer["source-layer"] });
    },
    removeLayer: (id) => layers.delete(id),
    setLayerZoomRange(id, min, max) {
      Object.assign(layers.get(id), { minzoom: min, maxzoom: max });
    },
    setLayoutProperty(id, key, value) {
      layers.get(id).layout[key] = value;
    },
  };
}
test("validates completed summaries and explicit display bounds", () => {
  const raw = {
    layers: {
      notableTrees: entry("notableTrees"),
      pollutionHistorical: entry("pollutionHistorical", { displayMaxzoom: 25 }),
      natureMonuments: entry("natureMonuments", { available: false }),
    },
  };
  assert.deepEqual(
    summaryLayers(raw).map((l) => l.id),
    ["notableTrees"],
  );
});
test("independent visibility preserves warm streams, generation and bounds refresh correctly", () => {
  const map = mapMock(),
    raw = {
      layers: {
        notableTrees: entry("notableTrees"),
        pollutionHistorical: entry("pollutionHistorical"),
      },
    };
  const layers = summaryLayers(raw);
  assert.deepEqual(
    installVectorSummaries(map, layers, { notableTrees: true }),
    ["notableTrees"],
  );
  assert.equal(map.sources.size, 1);
  assert.equal(map.layers.size, 1);
  const style = map.layers.values().next().value;
  assert.equal(style.maxzoom, 11);
  assert.ok(style.paint["circle-opacity"] > 0);
  assert.equal(style.paint["circle-radius"].at(-1), 4);
  const changed = layers.map((l) => ({
    ...l,
    tiles: l.tiles.map((t) => t.replace("g1", "g2")),
  }));
  installVectorSummaries(map, changed, { notableTrees: true });
  assert.equal(map.changes, 1);
  installVectorSummaries(map, changed, { notableTrees: true }, true);
  assert.equal(map.changes, 2);
  installVectorSummaries(
    map,
    changed.map((l) => ({ ...l, bounds: [22, 56, 27, 58] })),
    { notableTrees: true, pollutionHistorical: true },
  );
  assert.equal(map.sources.size, 2);
  assert.deepEqual(
    map.sources.values().next().value.serialize().bounds,
    [22, 56, 27, 58],
  );
  assert.equal(
    map.sources.values().next().value.serialize().attribution,
    "Verified provider",
  );
  const added = map.added;
  for (let i = 0; i < 100; i++)
    installVectorSummaries(
      map,
      changed.map((l) => ({ ...l, bounds: [22, 56, 27, 58] })),
      { notableTrees: i % 2 === 0, pollutionHistorical: i % 2 === 1 },
    );
  assert.equal(map.added, added, "toggle keeps warm source caches");
  installVectorSummaries(map, [], {});
  assert.equal(map.sources.size, 0);
  assert.equal(map.layers.size, 0);
});
test("one source failure never suppresses a working summary sibling", () => {
  const map = mapMock((id) => id.endsWith("notableTrees")),
    failures = [];
  const layers = summaryLayers({
    layers: {
      notableTrees: entry("notableTrees"),
      pollutionHistorical: entry("pollutionHistorical"),
    },
  });
  assert.deepEqual(
    installVectorSummaries(
      map,
      layers,
      { notableTrees: true, pollutionHistorical: true },
      false,
      (kind) => failures.push(kind),
    ),
    ["pollutionHistorical"],
  );
  assert.deepEqual(failures, ["notableTrees"]);
  assert.equal(map.sources.size, 1);
});
