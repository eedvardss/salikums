import { test } from "node:test";
import assert from "node:assert/strict";
import { mercatorGeometry, cadastralTile } from "../lib/map-layers.ts";
test("WMS metre geometry becomes correct longitude and latitude", () => {
  const result = mercatorGeometry({
    type: "Polygon",
    coordinates: [
      [
        [2685135.1844418896, 7750726.425900283],
        [0, 0],
        [0, 0],
        [2685135.1844418896, 7750726.425900283],
      ],
    ],
  });
  assert.ok(Math.abs(result.coordinates[0][0][0] - 24.120979761112398) < 1e-8);
  assert.ok(Math.abs(result.coordinates[0][0][1] - 56.954019338307006) < 1e-8);
  assert.deepEqual(result.coordinates[0][1], [0, 0]);
});
test("invalid and absent geometry cannot highlight a guessed parcel", () => {
  assert.equal(mercatorGeometry(null), null);
  assert.equal(mercatorGeometry({ type: "Point", coordinates: [1, 2] }), null);
  assert.equal(
    mercatorGeometry({ type: "Polygon", coordinates: [[[NaN, 1]]] }),
    null,
  );
});
test("cadastral tiles use shared same-origin caching without arbitrary upstream URLs", () => {
  assert.equal(
    cadastralTile("parcels"),
    "/api/v1/map/cadastre/parcels/{z}/{x}/{y}.png?v=256",
  );
  assert.equal(
    cadastralTile("buildings"),
    "/api/v1/map/cadastre/buildings/{z}/{x}/{y}.png?v=256",
  );
});
