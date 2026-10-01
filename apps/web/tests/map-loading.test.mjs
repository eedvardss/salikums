import { test } from "node:test";
import assert from "node:assert/strict";
import { settleMapSources, loadMapViewports } from "../lib/map-loading.ts";

function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => {
    resolve = yes;
    reject = no;
  });
  return { promise, resolve, reject };
}

test("six enabled viewport layers stay below backend concurrency and all finish", async () => {
  let active = 0,
    peak = 0,
    finished = 0;
  const jobs = Array.from({ length: 6 }, () => async () => {
    active++;
    peak = Math.max(peak, active);
    await new Promise((resolve) => setImmediate(resolve));
    active--;
    finished++;
  });
  await loadMapViewports(jobs, new AbortController().signal);
  assert.equal(peak, 3);
  assert.equal(finished, 6);
});

test("obsolete viewport jobs never start after cancellation", async () => {
  const abort = new AbortController();
  let started = 0;
  const jobs = Array.from({ length: 6 }, () => async () => {
    started++;
    abort.abort();
  });
  await loadMapViewports(jobs, abort.signal);
  assert.equal(started, 1);
});

test("adversarial failing jobs cannot strand independent queued layers", async () => {
  const started = [];
  let active = 0,
    peak = 0;
  const jobs = Array.from({ length: 30 }, (_, index) => async () => {
    started.push(index);
    active++;
    peak = Math.max(active, peak);
    await new Promise((resolve) => setImmediate(resolve));
    active--;
    if (index % 3 === 0) throw new Error(`failure-${index}`);
  });
  const failures = await loadMapViewports(jobs, new AbortController().signal);
  assert.equal(started.length, 30);
  assert.equal(peak, 3);
  assert.deepEqual(
    failures.map((item) => item.index),
    [0, 3, 6, 9, 12, 15, 18, 21, 24, 27],
  );
});

test("a fast cadastral result is published before a slow planning request finishes", async () => {
  const parcel = deferred(),
    planning = deferred();
  const seen = [];
  const done = settleMapSources(
    { parcel: parcel.promise, planning: planning.promise },
    new AbortController().signal,
    (key, value) => seen.push([key, value]),
  );
  parcel.resolve({ area: 100 });
  await Promise.resolve();
  assert.deepEqual(seen, [["parcel", { area: 100 }]]);
  planning.reject(new Error("Upstream unavailable"));
  assert.deepEqual(await done, ["planning"]);
  assert.equal(seen.length, 1);
});

test("superseded clicks cannot publish even if an upstream ignores cancellation", async () => {
  const old = deferred();
  const abort = new AbortController();
  const seen = [];
  const done = settleMapSources({ old: old.promise }, abort.signal, (key) =>
    seen.push(key),
  );
  abort.abort();
  old.resolve({ stale: true });
  await done;
  assert.deepEqual(seen, []);
});

test("null and empty successful responses remain distinct from failed sources", async () => {
  const seen = [];
  const failed = await settleMapSources(
    {
      parcel: Promise.resolve(null),
      planning: Promise.resolve({ items: [] }),
      building: Promise.reject(new Error("timeout")),
    },
    new AbortController().signal,
    (key, value) => seen.push([key, value]),
  );
  assert.deepEqual(failed, ["building"]);
  assert.deepEqual(seen, [
    ["parcel", null],
    ["planning", { items: [] }],
  ]);
});
