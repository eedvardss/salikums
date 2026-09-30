import { test } from "node:test";
import assert from "node:assert/strict";
import { settleMapSources } from "../lib/map-loading.ts";

function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => {
    resolve = yes;
    reject = no;
  });
  return { promise, resolve, reject };
}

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
