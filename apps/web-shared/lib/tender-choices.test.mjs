import assert from "node:assert/strict";
import test from "node:test";
import { areaChoices, dueChoices, valueChoices } from "./tender-choices.ts";

const results = {
  cpv_options: [
    { value: "45", label: "Celtniecība", total: 3 },
    { value: "09", label: null, total: 8 },
  ],
  due_counts: { 1: 2, 7: 3, 14: 0, later: 5 },
  value_counts: { published: 4, "1m": 1 },
  days: [{ date: "2026-10-12", total: 6 }],
};

test("areas come largest first, with the code where the source gives no name", () => {
  assert.deepEqual(
    areaChoices(results, "").map(({ value, label, count }) => [
      value,
      label,
      count,
    ]),
    [
      ["", "Visas jomas", null],
      ["09", "CPV 09", 8],
      ["45", "Celtniecība", 3],
    ],
  );
});

test("a selected area without tenders stays in the list", () => {
  assert.deepEqual(areaChoices(results, "33")[1], {
    value: "33",
    label: "CPV 33",
    title: "CPV 33",
    count: 0,
  });
});

test("deadline windows count everything; a chosen day joins them", () => {
  assert.equal(dueChoices(results, "")[0].count, 10);
  assert.deepEqual(dueChoices(results, "2026-10-12").at(-1), {
    value: "day",
    label: "12. oktobrī",
    count: 6,
  });
});

test("counts are unknown until the results arrive", () => {
  assert.ok(dueChoices(null, "").every(({ count }) => count === null));
  assert.ok(valueChoices(null).every(({ count }) => count === null));
});
