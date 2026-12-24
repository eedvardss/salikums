import { test } from "node:test";
import assert from "node:assert/strict";
import { createExpression } from "@maplibre/maplibre-gl-style-spec";
import {
  pointLayerPaint,
  pointLayerSummary,
  groupedPointInspection,
  closestPointFeatures,
} from "../lib/map-point-presentation.ts";

test("isolated and dense groups remain visible at every map zoom without giant bubbles", () => {
  const paint = pointLayerPaint();
  const radius = createExpression(paint["circle-radius"], "paint");
  assert.equal(radius.result, "success", JSON.stringify(radius.value));
  for (let zoom = 4; zoom <= 20; zoom += 0.25) {
    for (const properties of [
      {},
      { count: 1 },
      { count: 500 },
      { count: 10000 },
      { count: 1000000 },
    ]) {
      const pixels = radius.value.evaluate(
        { zoom },
        { type: "Point", properties },
      );
      assert.ok(
        pixels >= 2 && pixels <= 5,
        `${zoom}/${JSON.stringify(properties)}: ${pixels}`,
      );
      assert.ok(paint["circle-opacity"] >= 0.85);
    }
  }
});

test("group status reports represented records and never claims individual detail or national scope", () => {
  assert.equal(
    pointLayerSummary({
      features: [{}],
      total: 920,
      mode: "overview",
      detailComplete: false,
    }),
    "920 objekti · grupēti kartē",
  );
  assert.equal(
    pointLayerSummary({ features: [{}, {}], total: 2, detailComplete: true }),
    "2 objekti",
  );
  assert.match(
    pointLayerSummary({ features: [], limited: true }),
    /daļa objektu/,
  );
});

test("coincident records can be inspected at maximum zoom without inventing one record", () => {
  const result = groupedPointInspection({
    cluster: true,
    count: 42,
    caseNumber: "not-an-individual-case",
  });
  assert.match(result.items[0].title, /42 objekti/);
  assert.equal(
    JSON.stringify(result).includes("not-an-individual-case"),
    false,
  );
  assert.equal(groupedPointInspection({ count: 42 }), null);
  assert.equal(groupedPointInspection({ cluster: true, count: "bad" }), null);
});

test("dense clicks inspect the nearest real location and retain co-located records", () => {
  const point = (id, x, y) => ({
    id,
    geometry: { type: "Point", coordinates: [x, y] },
  });
  const records = [
    point("neighbour", 11, 10),
    point("first sale", 10, 10),
    point("second sale", 10, 10),
  ];
  const project = ([x, y]) => ({ x, y });
  assert.deepEqual(
    closestPointFeatures(records, { x: 10.1, y: 10 }, project).map((p) => p.id),
    ["first sale", "second sale"],
  );
  assert.deepEqual(
    closestPointFeatures(records, { x: 10.9, y: 10 }, project).map((p) => p.id),
    ["neighbour"],
  );
  assert.deepEqual(closestPointFeatures([], { x: 0, y: 0 }, project), []);
});
