import assert from "node:assert/strict";
import test from "node:test";
import { fetchNetwork, relationshipsUrl } from "./network-source.ts";

function stubFetch(responses) {
  const calls = [];
  globalThis.fetch = async (url) => {
    calls.push(url);
    return responses.shift();
  };
  return calls;
}

test("relationship URLs name the company and depth", () => {
  assert.equal(
    relationshipsUrl("40003", 2),
    "/api/v1/companies/40003/relationships?depth=2",
  );
});

test("a URL is fetched once and its request shared", async () => {
  const calls = stubFetch([{ ok: true, json: async () => ({ depth: 1 }) }]);
  const first = fetchNetwork("/shared");
  assert.equal(fetchNetwork("/shared"), first);
  assert.deepEqual(await first, { depth: 1 });
  assert.deepEqual(calls, ["/shared"]);
});

test("a failed request is dropped from the cache so it can be retried", async () => {
  const calls = stubFetch([
    { ok: false },
    { ok: true, json: async () => ({ depth: 2 }) },
  ]);
  await assert.rejects(fetchNetwork("/retry"), /Neizdevās ielādēt grafiku/);
  assert.deepEqual(await fetchNetwork("/retry"), { depth: 2 });
  assert.equal(calls.length, 2);
});

test("refetching an expired URL with a full cache keeps every other entry", async () => {
  const realNow = Date.now;
  let now = 1e12;
  Date.now = () => now;
  try {
    const calls = stubFetch(
      Array.from({ length: 30 }, (_, i) => ({
        ok: true,
        json: async () => ({ depth: i }),
      })),
    );
    // 23 current entries, then "/old", fetched long ago, fill the cache.
    const current = Array.from({ length: 23 }, (_, i) => `/full/${i}`);
    for (const url of current) await fetchNetwork(url);
    now -= 300001;
    await fetchNetwork("/old");
    now += 300001;
    await fetchNetwork("/old");
    const before = calls.length;
    for (const url of current) await fetchNetwork(url);
    assert.equal(calls.length, before, "no other entry was evicted");
  } finally {
    Date.now = realNow;
  }
});

test("a stale failure does not drop the newer request for its URL", async () => {
  const realNow = Date.now;
  let now = 2e12;
  Date.now = () => now;
  try {
    let fail;
    const calls = [];
    globalThis.fetch = (url) => {
      calls.push(url);
      return calls.length === 1
        ? new Promise((_, reject) => (fail = reject))
        : Promise.resolve({ ok: true, json: async () => ({ depth: 3 }) });
    };
    const stale = fetchNetwork("/stale");
    now += 300001;
    const newer = fetchNetwork("/stale");
    fail(new Error("offline"));
    await assert.rejects(stale);
    assert.equal(fetchNetwork("/stale"), newer);
    assert.equal(calls.length, 2);
  } finally {
    Date.now = realNow;
  }
});
