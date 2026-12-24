import test from "node:test";
import assert from "node:assert/strict";
import { industryDisplayRows } from "../lib/industry-comparison.ts";

const company = (id, rank) => ({ registration_number: id, name: id, rank });
const result = (own, items) => ({
  company: own,
  items,
  total: 500,
  ranked_total: 501,
});
const positions = (rows) =>
  rows.map((row) =>
    row.kind === "gap"
      ? `${row.from}-${row.to}`
      : `${row.company.rank}:${row.company.registration_number}`,
  );

test("selected company appears at its true position, not before better-ranked peers", () => {
  const data = result(company("own", 2), [
    company("first", 1),
    company("third", 3),
  ]);
  assert.deepEqual(positions(industryDisplayRows(data)), [
    "1:first",
    "2:own",
    "3:third",
  ]);
  assert.equal(data.items.length, 2);
});

test("out-of-window selected company has an explicit skipped-position row", () => {
  const peers = Array.from({ length: 10 }, (_, i) =>
    company(`peer-${i + 1}`, i + 1),
  );
  const rows = industryDisplayRows(result(company("own", 203), peers));
  assert.deepEqual(positions(rows).slice(-2), ["11-202", "203:own"]);
  assert.equal(rows.filter((row) => row.kind === "company").length, 11);
});

test("load more closes the gap without duplicating or relocating the selected company", () => {
  const peers = [
    company("first", 1),
    company("second", 2),
    company("fourth", 4),
    company("fifth", 5),
  ];
  assert.deepEqual(
    positions(industryDisplayRows(result(company("own", 3), peers))),
    ["1:first", "2:second", "3:own", "4:fourth", "5:fifth"],
  );
  assert.deepEqual(
    positions(
      industryDisplayRows(
        result(company("own", 3), [...peers, company("own", 3)]),
      ),
    ),
    ["1:first", "2:second", "3:own", "4:fourth", "5:fifth"],
  );
});

test("ineligible selected company stays visible but receives no invented rank", () => {
  assert.deepEqual(
    positions(
      industryDisplayRows(result(company("own", null), [company("first", 1)])),
    ),
    ["1:first", "null:own"],
  );
  assert.deepEqual(
    positions(industryDisplayRows(result(company("own", null), []))),
    ["null:own"],
  );
});

test("server positions are retained across pagination, never renumbered locally", () => {
  assert.deepEqual(
    positions(
      industryDisplayRows(
        result(company("own", 1), [company("p12", 12), company("p13", 13)]),
      ),
    ),
    ["1:own", "2-11", "12:p12", "13:p13"],
  );
});
