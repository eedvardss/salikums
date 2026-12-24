import assert from "node:assert/strict";
import test from "node:test";
import { programmeChoices, projectTotals } from "./funding-overview.ts";

const overview = {
  programs: [
    { program: "1420", projects: 5, finished: 4 },
    { program: "2127", projects: 3, finished: 0 },
  ],
};

test("totals add up the programmes", () => {
  assert.deepEqual(projectTotals(overview.programs), {
    projects: 8,
    finished: 4,
  });
});

test("each programme shows its projects; a missing one stays unknown", () => {
  assert.deepEqual(
    programmeChoices(overview).map(({ value, count }) => [value, count]),
    [
      ["all", 8],
      ["2127", 3],
      ["1420", 5],
      ["af", null],
    ],
  );
  assert.ok(programmeChoices(null).every(({ count }) => count === null));
});
