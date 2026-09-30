import test from "node:test";
import assert from "node:assert/strict";
import { pathDistance, polygonArea } from "../lib/map-measure.ts";

const radius = 6_371_008.8;
const degree = Math.PI / 180;
function close(actual, expected, tolerance = 1e-8) {
  assert.ok(Number.isFinite(actual), `Nonfinite measurement: ${actual}`);
  assert.ok(
    Math.abs(actual - expected) <=
      Math.max(tolerance, Math.abs(expected) * 1e-12),
    `${actual} differs from ${expected}`,
  );
}

test("empty, one-point and repeated-point paths have no length", () => {
  assert.equal(pathDistance([]), 0);
  assert.equal(pathDistance([[24, 57]]), 0);
  assert.equal(
    pathDistance([
      [24, 57],
      [24, 57],
      [24, 57],
    ]),
    0,
  );
});

test("known equatorial/meridional arcs and an antipodal distance", () => {
  close(
    pathDistance([
      [0, 0],
      [1, 0],
    ]),
    radius * degree,
  );
  close(
    pathDistance([
      [24, 56],
      [24, 57],
    ]),
    radius * degree,
  );
  close(
    pathDistance([
      [0, 0],
      [90, 0],
    ]),
    (radius * Math.PI) / 2,
  );
  close(
    pathDistance([
      [0, 0],
      [180, 0],
    ]),
    radius * Math.PI,
  );
});

test("path segments accumulate without an implicit closing edge", () => {
  const points = [
    [0, 0],
    [1, 0],
    [1, 1],
  ];
  close(pathDistance(points), 2 * radius * degree);
  close(pathDistance([...points].reverse()), pathDistance(points));
  assert.ok(pathDistance([...points, points[0]]) > pathDistance(points));
});

test("distance crosses the date line by the short arc and accepts wrapped worlds", () => {
  const expected = 2 * radius * degree;
  close(
    pathDistance([
      [179, 0],
      [-179, 0],
    ]),
    expected,
  );
  close(
    pathDistance([
      [179, 0],
      [181, 0],
    ]),
    expected,
  );
  close(
    pathDistance([
      [539, 0],
      [-539, 0],
    ]),
    expected,
  );
});

test("degenerate polygon rings return zero", () => {
  for (const points of [
    [],
    [[24, 57]],
    [
      [24, 57],
      [25, 57],
    ],
    [
      [24, 57],
      [24, 57],
      [24, 57],
    ],
    [
      [0, 0],
      [1, 0],
      [2, 0],
    ],
    [
      [0, 0],
      [1, 0],
      [2, 0],
      [0, 0],
    ],
    [
      [24, 0],
      [24, 1],
      [24, 2],
    ],
    [
      [24, 57],
      [24, 58],
      [24, 59],
    ],
  ])
    close(polygonArea(points), 0);
});

test("a spherical octant has area πR²/2, independently of winding or pole longitude", () => {
  const octant = [
    [0, 0],
    [90, 0],
    [0, 90],
  ];
  const expected = (Math.PI * radius ** 2) / 2;
  close(polygonArea(octant), expected);
  close(polygonArea([...octant].reverse()), expected);
  close(
    polygonArea([
      [0, 0],
      [90, 0],
      [145, 90],
    ]),
    expected,
  );
  close(
    polygonArea([
      [0, 0],
      [90, 0],
      [0, -90],
    ]),
    expected,
  );
});

test("a polar great-circle square encloses the expected spherical excess", () => {
  // Four right-isosceles spherical triangles. Their angle at the pole is π/2;
  // each base angle β satisfies cos β = cos(10°)/sqrt(1+cos²(10°)).
  const cos = Math.cos(10 * degree);
  const beta = Math.acos(cos / Math.sqrt(1 + cos ** 2));
  const expected = 4 * (2 * beta - Math.PI / 2) * radius ** 2;
  close(
    polygonArea([
      [0, 80],
      [90, 80],
      [180, 80],
      [-90, 80],
    ]),
    expected,
    0.1,
  );
});

test("date-line and wrapped-longitude polygons match the translated prime-meridian shape", () => {
  const base = [
    [-1, 0],
    [1, 0],
    [1, 1],
    [-1, 1],
  ];
  const dateline = [
    [179, 0],
    [-179, 0],
    [-179, 1],
    [179, 1],
  ];
  close(polygonArea(dateline), polygonArea(base), 0.02);
  close(
    polygonArea([
      [179, 0],
      [181, 0],
      [181, 1],
      [179, 1],
    ]),
    polygonArea(base),
    0.02,
  );
  assert.ok(polygonArea(dateline) < 30_000_000_000);
});

test("explicit closure, duplicate vertices and cyclic starts preserve area without mutation", () => {
  const points = [
    [24, 57],
    [24.001, 57],
    [24.001, 57.001],
    [24, 57.001],
  ];
  const copy = structuredClone(points);
  const area = polygonArea(points);
  assert.ok(area > 6_000 && area < 7_500);
  close(polygonArea([...points, points[0]]), area, 1e-5);
  close(polygonArea([points[0], points[0], ...points.slice(1)]), area, 1e-5);
  close(polygonArea([...points.slice(2), ...points.slice(0, 2)]), area, 1e-5);
  assert.deepEqual(points, copy);
});

test("tiny local polygons remain measurable instead of rounding to zero", () => {
  const area = polygonArea([
    [24, 57],
    [24.00001, 57],
    [24.00001, 57.00001],
    [24, 57.00001],
  ]);
  assert.ok(area > 0.65 && area < 0.7, String(area));
});

test("invalid coordinates do not masquerade as zero measurements", () => {
  for (const point of [
    [NaN, 0],
    [Infinity, 0],
    [0, NaN],
    [0, 91],
    [0, -91],
  ]) {
    assert.ok(Number.isNaN(pathDistance([[0, 0], point])));
    assert.ok(Number.isNaN(polygonArea([[0, 0], [1, 1], point])));
  }
});

test("antipodal polygon edges are explicitly undefined, not arbitrarily closed", () => {
  assert.ok(
    Number.isNaN(
      polygonArea([
        [0, 0],
        [180, 0],
        [0, 80],
      ]),
    ),
  );
});
