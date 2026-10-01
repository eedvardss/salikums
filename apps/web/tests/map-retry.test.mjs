import { test } from "node:test";
import assert from "node:assert/strict";
import { createMapRetry } from "../lib/map-retry.ts";

test("a second failure retries after recovery even without further map movement", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"], now: 100_000 });
  let requests = 0;
  const retry = createMapRetry(() => requests++);
  retry.schedule();
  t.mock.timers.tick(0);
  assert.equal(requests, 1);
  t.mock.timers.tick(1000);
  for (let i = 0; i < 20; i++) retry.schedule();
  t.mock.timers.tick(28_999);
  assert.equal(requests, 1);
  t.mock.timers.tick(1);
  assert.equal(requests, 2, "coalesced trailing retry survives the cooldown");
  retry.dispose();
});

test("leaving the map cancels pending retries and future requests", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"], now: 100_000 });
  let requests = 0;
  const retry = createMapRetry(() => requests++);
  retry.schedule();
  retry.dispose();
  retry.schedule();
  t.mock.timers.tick(60_000);
  assert.equal(requests, 0);
});
