import { test } from "node:test";
import assert from "node:assert/strict";
import {
  planMapViewport,
  findMapViewport,
  rememberMapViewport,
} from "../lib/map-viewport.ts";

const bounds = [24.11, 56.945, 24.13, 56.965];
const signal = () => new AbortController().signal;
function ready(box = bounds) {
  const plan = planMapViewport(box);
  assert.equal(plan.status, "ready");
  return plan;
}
function shift(box, lng = 0, lat = 0) {
  return [box[0] + lng, box[1] + lat, box[2] + lng, box[3] + lat];
}

test("twenty small pans request once per layer instead of on every move", () => {
  const cache = new Map();
  let queries = 0;
  for (let i = 0; i < 20; i++) {
    const plan = ready(shift(bounds, i * 0.0001));
    for (const kind of ["apartments", "buildings"]) {
      if (findMapViewport(cache, kind, plan.viewport, 15, 1000) === undefined) {
        queries++;
        rememberMapViewport(
          cache,
          kind,
          plan,
          15,
          { features: [], limited: false },
          signal(),
          1000,
        );
      }
    }
  }
  assert.equal(
    queries,
    2,
    "40 movement/layer combinations reuse two padded responses",
  );
});

test("limited cached results retain their warning and any zoom change refetches", () => {
  const cache = new Map();
  const data = { features: [1], limited: true };
  rememberMapViewport(cache, "apartments", ready(), 15, data, signal(), 1000);
  assert.equal(
    findMapViewport(
      cache,
      "apartments",
      ready(shift(bounds, 0.0001)).viewport,
      15,
      1001,
    ),
    data,
  );
  assert.equal(data.limited, true);
  assert.equal(
    findMapViewport(
      cache,
      "apartments",
      [24.115, 56.95, 24.125, 56.96],
      16,
      1001,
    ),
    undefined,
  );
  assert.equal(
    findMapViewport(cache, "apartments", bounds, 14.9, 1001),
    undefined,
  );
});

test("outside the cached padded bounds and other kinds never reuse it", () => {
  const cache = new Map();
  rememberMapViewport(cache, "land", ready(), 15, {}, signal(), 1000);
  assert.equal(
    findMapViewport(
      cache,
      "land",
      ready(shift(bounds, 0.006)).viewport,
      15,
      1001,
    ),
    undefined,
  );
  assert.equal(findMapViewport(cache, "houses", bounds, 15, 1001), undefined);
});

test("padding contains the visible area and respects source dimensions", () => {
  for (const box of [bounds, [24, 56, 24.49, 56.34], [24, 56, 24.5, 56.3]]) {
    const { viewport: v, query: q } = ready(box);
    assert.ok(q[0] <= v[0] && q[1] <= v[1] && q[2] >= v[2] && q[3] >= v[3]);
    assert.ok(q[2] - q[0] <= 0.5);
    assert.ok(q[3] - q[1] <= 0.35);
  }
  const { query } = ready();
  assert.ok(
    Math.abs((query[2] - query[0]) / (bounds[2] - bounds[0]) - 1.4) < 1e-8,
  );
});

test("coverage clipping handles Latvia edges without invalid server boxes", () => {
  const { viewport, query } = ready([20.7, 55.4, 20.9, 55.6]);
  assert.equal(viewport[0], 20.8);
  assert.equal(viewport[1], 55.5);
  assert.equal(query[0], 20.8);
  assert.equal(query[1], 55.5);
  const northEast = ready([28.3, 58.1, 28.5, 58.3]);
  assert.equal(northEast.query[2], 28.4);
  assert.equal(northEast.query[3], 58.2);
  assert.equal(planMapViewport([0, 0, 1, 1]).status, "outside");
});

test("wide and malformed viewports do not produce a query", () => {
  assert.equal(planMapViewport([24, 56, 24.6, 56.1]).status, "too-wide");
  assert.equal(planMapViewport([24, 56, 24.1, 56.4]).status, "too-wide");
  for (const box of [
    [NaN, 56, 24.1, 56.1],
    [24, 56, 24, 56.1],
    [24, 56, 24.1],
    [],
  ])
    assert.equal(planMapViewport(box).status, "invalid");
});

test("responses expire five minutes after fetching, not after cache access", () => {
  const cache = new Map();
  const data = {};
  rememberMapViewport(cache, "land", ready(), 15, data, signal(), 1000);
  assert.equal(findMapViewport(cache, "land", bounds, 15, 300999), data);
  assert.equal(findMapViewport(cache, "land", bounds, 15, 301000), undefined);
  assert.equal(cache.size, 0);
});

test("cache stays bounded and evicts least recently used entries", () => {
  const cache = new Map();
  for (let i = 0; i < 20; i++)
    rememberMapViewport(
      cache,
      `layer-${i}`,
      ready(),
      15,
      { i },
      signal(),
      1000,
    );
  assert.deepEqual(findMapViewport(cache, "layer-0", bounds, 15, 1001), {
    i: 0,
  });
  rememberMapViewport(
    cache,
    "layer-20",
    ready(),
    15,
    { i: 20 },
    signal(),
    1001,
  );
  assert.equal(cache.size, 20);
  assert.equal(findMapViewport(cache, "layer-1", bounds, 15, 1001), undefined);
  assert.deepEqual(findMapViewport(cache, "layer-0", bounds, 15, 1001), {
    i: 0,
  });
});

test("cancelled requests cannot populate the cache", () => {
  const cache = new Map();
  const abort = new AbortController();
  abort.abort();
  rememberMapViewport(cache, "land", ready(), 15, {}, abort.signal, 1000);
  assert.equal(cache.size, 0);
});

test("whole Latvia selects bounded national aggregates instead of rejecting the view", async () => {
  const { planPropertyViewport } = await import("../lib/map-viewport.ts");
  const plan = planPropertyViewport([19, 54, 30, 60], 6);
  assert.equal(plan.status, "ready");
  assert.equal(plan.overview, true);
  assert.deepEqual(plan.query, [20.8, 55.5, 28.4, 58.2]);
  assert.equal(plan.queryZoom, 6);
});

test("aggregate cache reuses exact viewport and floorzoom, never a moved subview", async () => {
  const { planPropertyViewport } = await import("../lib/map-viewport.ts");
  const cache = new Map();
  const plan = planPropertyViewport([21, 56, 27, 58], 6);
  const data = { mode: "overview", total: 61053, features: [] };
  rememberMapViewport(
    cache,
    "newBuildings",
    plan,
    plan.queryZoom,
    data,
    signal(),
  );
  for (const zoom of [6.1, 6.9]) {
    const moved = planPropertyViewport([21, 56, 27, 58], zoom);
    assert.equal(
      findMapViewport(cache, "newBuildings", moved.viewport, moved.queryZoom),
      data,
    );
  }
  const moved = planPropertyViewport([22, 56.5, 26, 57.5], 6.3);
  assert.equal(
    findMapViewport(cache, "newBuildings", moved.viewport, moved.queryZoom),
    undefined,
  );
  const nextZoom = planPropertyViewport([21, 56, 27, 58], 7.1);
  assert.equal(
    findMapViewport(
      cache,
      "newBuildings",
      nextZoom.viewport,
      nextZoom.queryZoom,
    ),
    undefined,
  );
  const closer = planPropertyViewport(bounds, 8);
  assert.equal(
    findMapViewport(cache, "newBuildings", closer.viewport, closer.queryZoom),
    undefined,
  );
});

test("regional and close dense views use exact visible boxes without national substitution or padding", async () => {
  const { planPropertyViewport } = await import("../lib/map-viewport.ts");
  for (const zoom of [4, 6.8, 8, 11.9, 12, 16, 20]) {
    const viewport = [24, 56.8, 24.2, 57];
    const plan = planPropertyViewport(viewport, zoom);
    assert.deepEqual(plan.query, viewport);
    assert.deepEqual(plan.viewport, viewport);
    assert.equal(plan.queryZoom, Math.floor(zoom));
  }
});

test("street zoom returns individual objects while large screens still receive overview", async () => {
  const { planPropertyViewport } = await import("../lib/map-viewport.ts");
  assert.equal(planPropertyViewport(bounds, 13).overview, false);
  assert.equal(planPropertyViewport([21, 56, 27, 58], 12).overview, true);
  assert.equal(planPropertyViewport([0, 0, 1, 1], 6).status, "outside");
  assert.equal(planPropertyViewport(bounds, NaN).status, "invalid");
});

test("1000 distinct aggregate viewplans retain at most 20 exact coverage entries", async () => {
  const { planPropertyViewport } = await import("../lib/map-viewport.ts");
  const cache = new Map();
  let last;
  for (let i = 0; i < 1000; i++) {
    const bbox = [24 + i * 0.00001, 56.9, 24.1 + i * 0.00001, 57];
    const plan = planPropertyViewport(bbox, 20);
    const data = {
      aggregates: true,
      complete: true,
      detailComplete: false,
      coverageBounds: plan.query,
      total: 501,
    };
    rememberMapViewport(
      cache,
      "land",
      plan,
      plan.queryZoom,
      data,
      signal(),
      1000,
    );
    assert.equal(findMapViewport(cache, "land", plan.viewport, 20, 1000), data);
    assert.equal(
      findMapViewport(
        cache,
        "land",
        [bbox[0] + 0.000001, bbox[1], bbox[2], bbox[3]],
        20,
        1000,
      ),
      undefined,
    );
    assert.ok(cache.size <= 20);
    last = plan;
  }
  assert.equal(cache.size, 20);
  assert.equal(
    findMapViewport(cache, "land", [24, 56.9, 24.1, 57], 20, 1000),
    undefined,
  );
  assert.equal(
    findMapViewport(cache, "land", last.viewport, 19, 1000),
    undefined,
  );
});
