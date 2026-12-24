import { test } from "node:test";
import assert from "node:assert/strict";
import { measureMapReadiness } from "../lib/map-performance.ts";

test("long-lived map timings are bounded and removed maps stop recording", () => {
  const original = process.env.NODE_ENV;
  process.env.NODE_ENV = "development";
  const listeners = new Map();
  const map = {
    on(name, callback) {
      listeners.set(name, callback);
    },
    loaded: () => true,
    getZoom: () => 12,
    triggerRepaint() {},
  };
  const names = [
    "salikums-map:first-render",
    "salikums-map:view-ready",
    "salikums-map:tile-ready",
  ];
  names.forEach((name) => performance.clearMeasures(name));
  performance.measure("unrelated-map-test", { start: 0, end: 1 });
  try {
    const state = measureMapReadiness(map);
    state.sourcesReady();
    listeners.get("idle")();
    for (let i = 0; i < 2500; i++) {
      listeners.get("movestart")();
      listeners.get("moveend")();
      const finish = state.beginData();
      listeners.get("idle")();
      finish();
      finish();
      listeners.get("idle")();
      const event = {
        sourceId: "test",
        coord: { key: String(i), canonical: { z: 12, x: i, y: 1 } },
      };
      listeners.get("sourcedataloading")(event);
      listeners.get("sourcedata")(event);
      for (const name of names)
        assert.ok(performance.getEntriesByName(name).length <= 1000);
    }
    const counts = names.map(
      (name) => performance.getEntriesByName(name).length,
    );
    listeners.get("remove")();
    listeners.get("sourcedataloading")({
      sourceId: "late",
      coord: { key: "late" },
    });
    listeners.get("sourcedata")({ sourceId: "late", coord: { key: "late" } });
    listeners.get("movestart")();
    listeners.get("idle")();
    assert.deepEqual(
      names.map((name) => performance.getEntriesByName(name).length),
      counts,
    );
    assert.equal(performance.getEntriesByName("unrelated-map-test").length, 1);
  } finally {
    if (original === undefined) delete process.env.NODE_ENV;
    else process.env.NODE_ENV = original;
    names.forEach((name) => performance.clearMeasures(name));
    performance.clearMeasures("unrelated-map-test");
  }
});
