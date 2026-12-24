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
    16,
  );
});
test("tilted views widen the scene search", async () => {
  const { paddedViewBounds } = await import("../lib/map-reality.ts");
  const bounds = {
    getWest: () => 24,
    getSouth: () => 56,
    getEast: () => 25,
    getNorth: () => 57,
  };
  const flat = paddedViewBounds({ getBounds: () => bounds, getPitch: () => 0 });
  const tilted = paddedViewBounds({
    getBounds: () => bounds,
    getPitch: () => 60,
  });
  assert.ok(flat[0] < 24 && tilted[0] < flat[0] && tilted[3] > flat[3]);
});
test("zoomed-out cities keep to coarse detail", async () => {
  const { sseForZoom, MIN_REALITY_ZOOM } =
    await import("../lib/map-reality.ts");
  assert.equal(sseForZoom(17), 6);
  assert.ok(sseForZoom(14) > sseForZoom(15) && sseForZoom(12) > 400);
  assert.deepEqual(
    visibleRealityScenes(
      scenes,
      [24, 56.9, 24.2, 57.1],
      MIN_REALITY_ZOOM - 0.1,
    ),
    [],
  );
  assert.equal(
    visibleRealityScenes(
      Array.from({ length: 42 }, (_, i) => ({ ...scenes[0], id: String(i) })),
      [24, 56.9, 24.2, 57.1],
      10,
    ).length,
    42,
  );
});
test("coverage filter hatches only the covered rectangle", async () => {
  const { coverageFilter } = await import("../lib/map-reality.ts");
  assert.equal(coverageFilter([]), null);
  const filter = coverageFilter([[24.1, 56.94, 24.12, 56.96]]);
  assert.equal(filter[0], ">");
  const lines = filter[1][1].coordinates;
  assert.ok(lines.length > 20);
  assert.ok(
    lines.every(
      ([a, b]) => a[0] > 24.1 && b[0] < 24.12 && a[1] > 56.94 && a[1] < 56.96,
    ),
  );
});
