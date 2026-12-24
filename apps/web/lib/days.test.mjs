import assert from "node:assert/strict";
import test from "node:test";
import {
  dayHeading,
  dayParts,
  dayRange,
  daysBetween,
  groupByDay,
  onDay,
} from "./days.ts";

test("day headings name today and tomorrow and drop the current year", () => {
  assert.equal(
    dayHeading("2026-10-12", "2026-10-11"),
    "Rīt · pirmdiena, 12. oktobris",
  );
  assert.equal(
    dayHeading("2026-10-11", "2026-10-11"),
    "Šodien · svētdiena, 11. oktobris",
  );
  assert.equal(
    dayHeading("2026-10-15", "2026-10-11"),
    "Ceturtdiena, 15. oktobris",
  );
  assert.equal(
    dayHeading("2025-12-31", "2026-10-11"),
    "Trešdiena, 31. decembris 2025",
  );
  assert.equal(dayHeading("2026-10-15"), "Ceturtdiena, 15. oktobris 2026");
  assert.equal(onDay("2026-10-12"), "12. oktobrī");
});

test("day arithmetic and ranges cross month ends", () => {
  assert.equal(daysBetween("2026-10-11", "2026-11-01"), 21);
  assert.deepEqual(dayRange("2026-10-30", 3), [
    "2026-10-30",
    "2026-10-31",
    "2026-11-01",
  ]);
  assert.deepEqual(dayParts("2026-10-17"), {
    weekday: 6,
    letter: "S",
    date: 17,
    month: "okt.",
    weekend: true,
  });
});

test("grouping keeps order and starts a new group when the day changes", () => {
  const rows = [
    { d: "2026-10-12T05:00" },
    { d: "2026-10-12" },
    { d: null },
    { d: "2026-10-13" },
  ];
  assert.deepEqual(
    groupByDay(rows, (r) => r.d).map((g) => [g.day, g.items.length]),
    [
      ["2026-10-12", 2],
      [null, 1],
      ["2026-10-13", 1],
    ],
  );
});
