import assert from "node:assert/strict";
import test from "node:test";
import { tabKeyTarget } from "./tablist.ts";

test("arrows move one tab and wrap at both ends", () => {
  assert.equal(tabKeyTarget("ArrowRight", 0, 4), 1);
  assert.equal(tabKeyTarget("ArrowRight", 3, 4), 0);
  assert.equal(tabKeyTarget("ArrowLeft", 2, 4), 1);
  assert.equal(tabKeyTarget("ArrowLeft", 0, 4), 3);
});

test("Home and End jump to the first and last tab", () => {
  assert.equal(tabKeyTarget("Home", 2, 4), 0);
  assert.equal(tabKeyTarget("End", 1, 4), 3);
});

test("other keys are left to the browser", () => {
  for (const key of ["Enter", " ", "Tab", "ArrowDown", "a"])
    assert.equal(tabKeyTarget(key, 1, 4), null);
});
