import { test } from "node:test";
import assert from "node:assert/strict";
import {
  classSummary,
  countsSummary,
  groupCounts,
  rightDates,
  rightNumber,
  rightTitle,
} from "../lib/ip-rights.ts";

const right = (values = {}) => ({
  id: "lrpv:trademark:1",
  kind: "trademark",
  source: "lrpv:trademark",
  application_number: "M-23-251",
  registration_number: "M 78 999",
  title: "TESTMOKA",
  mark_type: "Word",
  mark_type_label: "Vārdiska",
  status: "Registered",
  status_label: "Reģistrēta",
  status_group: "active",
  applied_on: "2023-03-22",
  registered_on: "2023-10-20",
  published_on: "2023-10-20",
  expires_on: "2033-03-22",
  ended_on: null,
  classes: [],
  owner: { name: "AS", match_method: "name", match_label: "precīzs nosaukums" },
  ...values,
});

test("marks without words are named by their type", () => {
  assert.equal(rightTitle(right()), "TESTMOKA");
  assert.equal(
    rightTitle(right({ title: null, mark_type_label: "Grafiska" })),
    "Grafiska zīme",
  );
  assert.equal(
    rightTitle(right({ title: null, kind: "design" })),
    "Dizainparaugs",
  );
});

test("dates and numbers follow the register wording", () => {
  assert.equal(
    rightDates(right()),
    "reģistrēta 20.10.2023. · spēkā līdz 22.03.2033.",
  );
  assert.equal(
    rightDates(
      right({
        status_group: "ended",
        ended_on: "2020-01-02",
        expires_on: "2033-03-22",
      }),
    ),
    "reģistrēta 20.10.2023. · beigusies 02.01.2020.",
  );
  assert.equal(
    rightDates(right({ registered_on: null, status_group: "pending" })),
    "pieteikta 22.03.2023.",
  );
  assert.equal(rightNumber(right()), "Vārdiska · M 78 999");
  assert.equal(
    rightNumber(right({ registration_number: null })),
    "Vārdiska · pieteikums M-23-251",
  );
});

test("counts add marks and designs, active first", () => {
  const counts = {
    trademark: { active: 3, pending: 0, ended: 5, total: 8 },
    design: { active: 1, pending: 1, ended: 0, total: 2 },
  };
  assert.deepEqual(groupCounts(counts), {
    active: 4,
    pending: 1,
    ended: 5,
    total: 10,
  });
  assert.equal(countsSummary(counts), "4 spēkā · 1 izskatīšanā · 5 beigušās");
});

test("only the first classes are named", () => {
  const classes = [32, 33, 35, 41].map((number) => ({
    number,
    label: `K${number}`,
  }));
  const { shown, more } = classSummary(classes);
  assert.deepEqual(shown, ["32 · K32", "33 · K33", "35 · K35"]);
  assert.deepEqual(more, ["41 · K41"]);
  assert.deepEqual(classSummary([{ number: "21-01", label: null }]).shown, [
    "21-01",
  ]);
});
