import { test } from "node:test";
import assert from "node:assert/strict";
import { nextDetailTiles, preloadDetailTiles } from "../lib/map-preload.ts";

const layer = {
  tileUrl: "/api/v1/map/planning/zoning/{z}/{x}/{y}.png",
  minzoom: 4,
};

test("preloads native next-zoom tiles and skips prepared country views and capped sources", () => {
  const urls = nextDetailTiles(24.12, 56.95, 12.1, [layer]);
  assert.equal(urls.length, 4);
  assert.ok(urls.every((url) => url.includes("/14/")));
  assert.equal(nextDetailTiles(24.12, 56.95, 6, [layer]).length, 0);
  assert.equal(
    nextDetailTiles(24.12, 56.95, 18, [{ ...layer, maxzoom: 18 }]).length,
    0,
  );
  assert.equal(nextDetailTiles(NaN, 56.95, 12, [layer]).length, 0);
});

test("respects official coverage and does not prefetch third-party or GeoJSON sources", () => {
  const bounds = [23.9, 56.8, 24.4, 57.1];
  assert.equal(
    nextDetailTiles(26.75, 56.34, 12, [{ ...layer, bounds }]).length,
    0,
  );
  assert.equal(
    nextDetailTiles(24.12, 56.95, 12, [
      { minzoom: 4 },
      { ...layer, tileUrl: "https://example.com/tile.png" },
    ]).length,
    0,
  );
  assert.equal(nextDetailTiles(24.12, 56.95, 12, [layer, layer]).length, 4);
});

test("two concurrent low-priority requests at most; pan cancellation stops the queue", async () => {
  const controller = new AbortController();
  const seen = new Map();
  let active = 0,
    peak = 0,
    calls = 0;
  await preloadDetailTiles(
    ["a", "b", "c", "d"],
    controller.signal,
    seen,
    async (_, options) => {
      calls++;
      active++;
      peak = Math.max(peak, active);
      assert.equal(options.priority, "low");
      await new Promise((resolve) => setTimeout(resolve, 5));
      active--;
      controller.abort();
      return { ok: true, arrayBuffer: async () => new ArrayBuffer(0) };
    },
  );
  assert.equal(peak, 2);
  assert.equal(calls, 2);
  assert.equal(seen.size, 0);
});

test("only complete successes are remembered; cache stays bounded and skips repeat work", async () => {
  const seen = new Map(
    Array.from({ length: 256 }, (_, i) => [`old-${i}`, Date.now() + 60000]),
  );
  let calls = 0;
  const request = async (url) => {
    calls++;
    return { ok: url !== "bad", arrayBuffer: async () => new ArrayBuffer(0) };
  };
  await preloadDetailTiles(
    ["good", "bad"],
    new AbortController().signal,
    seen,
    request,
  );
  assert.equal(seen.size, 256);
  assert.equal(seen.has("bad"), false);
  assert.equal(seen.has("good"), true);
  await preloadDetailTiles(
    ["good"],
    new AbortController().signal,
    seen,
    request,
  );
  assert.equal(calls, 2);
});
