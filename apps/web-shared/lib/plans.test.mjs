import assert from "node:assert/strict";
import test from "node:test";
import { parsePlanFilters, serializePlanFilters } from "./plans.ts";

test("malformed filters fall back to the plans still ahead", () => {
  assert.deepEqual(parsePlanFilters("period=never&company=12&project=x"), {
    q: "",
    period: "upcoming",
    company: "",
    project: "",
  });
});

test("a link carries only what was changed", () => {
  assert.equal(serializePlanFilters(parsePlanFilters("period=upcoming")), "");
  const query = "q=ce%C4%BCi&period=all&company=12345678901";
  assert.equal(serializePlanFilters(parsePlanFilters(query)), query);
});
