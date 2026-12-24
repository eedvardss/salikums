import { test } from "node:test";
import assert from "node:assert/strict";
import {
  createMapSnapshotCache,
  createSnapshotPublisher,
} from "../lib/map-snapshots.ts";

test("zoom, pan, remount and off/on share one national load and publication", async () => {
  let requests = 0,
    publications = 0,
    finish;
  const data = {
    type: "FeatureCollection",
    features: [{ id: "riga" }, { id: "liepaja" }],
  };
  const cache = createMapSnapshotCache(() => {
    requests++;
    return new Promise((resolve) => {
      finish = resolve;
    });
  });
  const publish = createSnapshotPublisher();
  const source = {
    setData(value) {
      assert.equal(value, data);
      publications++;
    },
  };
  const pending = Array.from({ length: 10 }, () =>
    cache.load("/national").then((value) => publish(source, value)),
  );
  assert.equal(requests, 1);
  assert.equal(cache.peek("/national"), undefined);
  finish(data);
  await Promise.all(pending);
  assert.equal(cache.peek("/national"), data);
  for (let zoom = 3; zoom <= 18; zoom++)
    publish(source, await cache.load("/national"));
  assert.equal(requests, 1);
  assert.equal(publications, 1);
  const remounted = {
    setData() {
      publications++;
    },
  };
  publish(remounted, await cache.load("/national"));
  assert.equal(publications, 2);
  assert.equal(requests, 1);
});

test("failed loads retry and cached price bundles retain every zoom resolution", async () => {
  let requests = 0;
  const bundle = {
    1000: { features: [1] },
    5000: { features: [2] },
    20000: { features: [3] },
  };
  const cache = createMapSnapshotCache(async () => {
    if (++requests === 1) throw new Error("offline");
    return bundle;
  });
  await assert.rejects(cache.load("/prices/apartment.json"));
  for (const size of [20000, 5000, 1000, 5000, 20000])
    assert.equal(
      (await cache.load("/prices/apartment.json"))[size],
      bundle[size],
    );
  assert.equal(requests, 2);
});
