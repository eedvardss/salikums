import { test } from "node:test";
import assert from "node:assert/strict";
import { createTileRetry } from "../lib/map-tile-retry.ts";

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

test("a failing source is reloaded with backoff a bounded number of times", async () => {
  const calls = [];
  const retry = createTileRetry((id) => calls.push(id), [5, 5, 5]);
  for (let i = 0; i < 8; i++) {
    retry.report("overlay");
    retry.report("overlay"); // duplicate failures in one window coalesce
    await wait(12);
  }
  assert.equal(calls.length, 3);
  retry.dispose();
});

test("success resets the budget and disposal cancels pending reloads", async () => {
  const calls = [];
  const retry = createTileRetry((id) => calls.push(id), [5]);
  retry.report("a");
  await wait(12);
  assert.equal(calls.length, 1);
  retry.succeeded("a");
  retry.report("a");
  retry.dispose();
  await wait(12);
  assert.equal(calls.length, 1);
});

test("idle after errored tiles does not reset the retry budget", async () => {
  const calls = [];
  const retry = createTileRetry((id) => calls.push(id), [5, 5]);
  for (let i = 0; i < 8; i++) {
    retry.report("a");
    // MapLibre reports isSourceLoaded even when every tile errored.
    retry.succeeded("a");
    await wait(12);
  }
  assert.equal(calls.length, 2);
  retry.dispose();
});
