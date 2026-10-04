import test from "node:test";
import assert from "node:assert/strict";
import { visibleRealityScenes } from "../lib/map-reality.ts";

const scenes = [
  { id: "one", bounds: [24, 56.9, 24.2, 57.1] },
  { id: "two", bounds: [25, 56.9, 25.2, 57.1] },
];
test("no model payload at country zoom or outside coverage", () => {
  assert.deepEqual(visibleRealityScenes(scenes, [20, 55, 29, 59], 6), []);
  assert.deepEqual(visibleRealityScenes(scenes, [23, 56, 23.1, 56.1], 17), []);
});
test("include a visible edge even when the dataset center is offscreen", () => {
  assert.deepEqual(
    visibleRealityScenes(scenes, [24.19, 57, 24.21, 57.2], 16).map((s) => s.id),
    ["one"],
  );
});
test("bound simultaneous tilesets", () => {
  assert.equal(
    visibleRealityScenes(
      Array.from({ length: 30 }, (_, i) => ({ ...scenes[0], id: String(i) })),
      [24, 57, 24.1, 57.1],
      16,
    ).length,
    6,
  );
});
