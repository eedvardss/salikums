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
  replaceNativePointsBelow: null,
  representation: "source-object-locations",
  anchors: "source_geometry",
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
      natureMonuments: entry("natureMonuments"),
      degradedBuildings: entry("degradedBuildings", { displayMaxzoom: 25 }),
      buildings: entry("buildings", { available: false }),
    },
  };
  assert.deepEqual(
    summaryLayers(raw).map((l) => l.id),
    ["natureMonuments"],
  );
});
test("independent visibility preserves warm streams, generation and bounds refresh correctly", () => {
  const map = mapMock(),
    raw = {
      layers: {
        natureMonuments: entry("natureMonuments"),
        degradedBuildings: entry("degradedBuildings"),
      },
    };
  const layers = summaryLayers(raw);
  assert.deepEqual(
    installVectorSummaries(map, layers, { natureMonuments: true }),
    ["natureMonuments"],
  );
  assert.equal(map.sources.size, 1);
  assert.equal(map.layers.size, 1);
  const style = map.layers.values().next().value;
  assert.equal(style.maxzoom, 11);
  assert.ok(style.paint["circle-opacity"] > 0);
  assert.equal(style.paint["circle-radius"][2][0], "zoom");
  assert.equal(style.paint["circle-radius"].at(-1), 2.4);
  const changed = layers.map((l) => ({
    ...l,
    tiles: l.tiles.map((t) => t.replace("g1", "g2")),
  }));
  installVectorSummaries(map, changed, { natureMonuments: true });
  assert.equal(map.changes, 1);
  installVectorSummaries(map, changed, { natureMonuments: true }, true);
  assert.equal(map.changes, 2);
  installVectorSummaries(
    map,
    changed.map((l) => ({ ...l, bounds: [22, 56, 27, 58] })),
    { natureMonuments: true, degradedBuildings: true },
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
      { natureMonuments: i % 2 === 0, degradedBuildings: i % 2 === 1 },
    );
  assert.equal(map.added, added, "toggle keeps warm source caches");
  installVectorSummaries(map, [], {});
  assert.equal(map.sources.size, 0);
  assert.equal(map.layers.size, 0);
});
test("one source failure never suppresses a working summary sibling", () => {
  const map = mapMock((id) => id.endsWith("natureMonuments")),
    failures = [];
  const layers = summaryLayers({
    layers: {
      natureMonuments: entry("natureMonuments"),
      degradedBuildings: entry("degradedBuildings"),
    },
  });
  assert.deepEqual(
    installVectorSummaries(
      map,
      layers,
      { natureMonuments: true, degradedBuildings: true },
      false,
      (kind) => failures.push(kind),
    ),
    ["degradedBuildings"],
  );
  assert.deepEqual(failures, ["natureMonuments"]);
  assert.equal(map.sources.size, 1);
});

test("rejects old centroid manifests and leaves real point layers native", () => {
  assert.deepEqual(summaryLayers({layers: {
    notableTrees: entry("notableTrees"),
    pollutionHistorical: entry("pollutionHistorical"),
    natureMonuments: entry("natureMonuments", {representation: "counted-object-centres", anchors: "object_bounds_centres"}),
    degradedBuildings: entry("degradedBuildings", {replaceNativePointsBelow: 11}),
  }}), []);
});

test("retiring summaries removes their old sources so native points stay visible", () => {
  const map = mapMock();
  map.addSource("summary-vector-notableTrees", {type: "vector"});
  map.addLayer({id: "notableTrees-vector-summary", source: "summary-vector-notableTrees"});
  installVectorSummaries(map, [], {notableTrees: true});
  assert.equal(map.sources.size, 0);
  assert.equal(map.layers.size, 0);
});
