import { test } from "node:test";
import assert from "node:assert/strict";
import { installVectorLayers } from "../lib/map-vector-overlays.ts";

function fakeMap(fail = () => false) {
  const sources = new Map(),
    layers = new Map();
  return {
    sources,
    layers,
    getSource: (id) => sources.get(id),
    addSource(id, config) {
      if (fail("source", id)) throw new Error("Source failure");
      sources.set(id, {
        serialize: () => config,
        setTiles: (tiles) => {
          config.tiles = tiles;
        },
      });
    },
    removeSource(id) {
      assert.ok([...layers.values()].every((layer) => layer.source !== id));
      sources.delete(id);
    },
    getStyle: () => ({
      sources: Object.fromEntries(sources),
      layers: [...layers.values()],
    }),
    getLayer: (id) => layers.get(id) ?? (id === "parcels" ? {} : undefined),
    addLayer(layer) {
      if (fail("layer", layer.id)) return;
      layers.set(layer.id, {
        ...structuredClone(layer),
        sourceLayer: layer["source-layer"],
      });
    },
    removeLayer: (id) => layers.delete(id),
    setLayoutProperty(id, key, value) {
      if (layers.has(id)) layers.get(id).layout[key] = value;
    },
  };
}
const layer = (id, url = "shared") => ({
  id,
  sourceLayer: id,
  tiles: [`/api/v1/map/${url}/{z}/{x}/{y}.mvt`],
  minzoom: 4,
  maxzoom: 16,
  bounds: [20.8, 55.5, 28.4, 58.2],
});

test("500 partition, grouping, coverage and toggle transitions leave no orphan sources", () => {
  const map = fakeMap();
  map.sources.set("base", {});
  for (let i = 0; i < 500; i++) {
    const ids = i % 3 === 0 ? ["a"] : ["a", "b", "c"];
    const layers = ids.map((id) => ({
      ...layer(id, i % 2 ? id : "shared"),
      bounds: i % 7 ? [20.8, 55.5, 28.4, 58.2] : [21, 56, 27, 58],
    }));
    const active = Object.fromEntries(ids.map((id) => [id, i % 2 === 0]));
    assert.deepEqual(
      installVectorLayers(
        map,
        layers,
        active,
        "overlay-vector-1",
        i % 11 === 0,
      ),
      ids,
    );
    assert.ok(map.sources.size <= ids.length + 1);
    assert.equal(map.layers.size, ids.length * 3);
    assert.ok(
      [...map.layers.values()].every(
        (layer) =>
          layer.layout.visibility === (i % 2 === 0 ? "visible" : "none"),
      ),
    );
  }
  installVectorLayers(map, [], {}, "overlay-vector-1");
  assert.deepEqual([...map.sources.keys()], ["base"]);
});

test("failed source and silently rejected style keep healthy siblings installed", () => {
  const map = fakeMap((type, id) =>
    type === "source"
      ? id.endsWith("-badSource")
      : id === "badStyle-vector-line",
  );
  const failures = [];
  const installed = installVectorLayers(
    map,
    ["goodA", "badSource", "badStyle", "goodB"].map((id) => layer(id, id)),
    {},
    "overlay-vector-1",
    false,
    (kind) => failures.push(kind),
  );
  assert.deepEqual(installed, ["goodA", "goodB"]);
  assert.deepEqual(failures, ["badSource", "badStyle"]);
  assert.equal(map.sources.size, 2);
  assert.equal(map.layers.size, 6);
});

test("changed source-layer identity replaces stale styles without duplicating source", () => {
  const map = fakeMap();
  installVectorLayers(map, [layer("a")], { a: true }, "overlay-vector-1");
  installVectorLayers(
    map,
    [{ ...layer("a"), sourceLayer: "updated" }],
    { a: true },
    "overlay-vector-1",
  );
  assert.equal(map.sources.size, 1);
  assert.ok(
    [...map.layers.values()].every(
      (layer) => layer["source-layer"] === "updated",
    ),
  );
});

test("unchanged manifests retain runtime layers without reinstallation", () => {
  const map = fakeMap();
  let adds = 0;
  const addLayer = map.addLayer;
  map.addLayer = function (layer) {
    adds++;
    addLayer.call(this, layer);
  };
  for (let i = 0; i < 100; i++)
    installVectorLayers(map, [layer("a")], { a: true }, "overlay-vector-1");
  assert.equal(adds, 3);
});
