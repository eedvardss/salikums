import { test } from "node:test";
import assert from "node:assert/strict";
import {
  addRecentCompany,
  parseRecentCompanies,
  recentCompaniesLimit,
  recentViewLabel,
  serializeRecentCompanies,
} from "../lib/recent-companies.ts";

const sample = { id: "40003900011", name: 'SIA "Testtel"' };

test("a view moves the company to the top with a fresh time", () => {
  let items = addRecentCompany([], sample, 1000);
  items = addRecentCompany(items, { id: "40003900008", name: "AS X" }, 2000);
  items = addRecentCompany(items, sample, 3000);
  assert.deepEqual(
    items.map(({ id, viewedAt }) => [id, viewedAt]),
    [
      ["40003900011", 3000],
      ["40003900008", 2000],
    ],
  );
});

test("the list is capped, dropping the oldest views", () => {
  let items = [];
  for (let index = 0; index < recentCompaniesLimit + 5; index++)
    items = addRecentCompany(
      items,
      { id: `4000000000${index}`, name: `Firma ${index}` },
      index + 1,
    );
  assert.equal(items.length, recentCompaniesLimit);
  assert.equal(items[0].name, `Firma ${recentCompaniesLimit + 4}`);
  assert.equal(items.at(-1).name, "Firma 5");
});

test("invalid entries are not recorded", () => {
  assert.deepEqual(addRecentCompany([], { id: "", name: "X" }, 1), []);
  assert.deepEqual(addRecentCompany([], { id: "1/../x", name: "X" }, 1), []);
  assert.deepEqual(
    addRecentCompany([], { id: "40003900011", name: " " }, 1),
    [],
  );
});

test("stored data round-trips", () => {
  const items = addRecentCompany([], sample, 1_700_000_000_000);
  assert.deepEqual(
    parseRecentCompanies(serializeRecentCompanies(items)),
    items,
  );
});

test("damaged or foreign storage reads as an empty or filtered list", () => {
  for (const raw of [null, "", "not json", "null", "42", "[]", '{"items":{}}'])
    assert.deepEqual(parseRecentCompanies(raw), []);
  const raw = JSON.stringify({
    items: [
      { id: "40003900011", name: "Testtel", viewedAt: 5 },
      { id: "40003900011", name: "Testtel (old)", viewedAt: 2 },
      { id: "40003900008", name: "AS X", viewedAt: 9 },
      { id: 4, name: "Number id", viewedAt: 3 },
      { id: "<script>", name: "Bad id", viewedAt: 3 },
      { id: "40003000000", name: "", viewedAt: 3 },
      { id: "40003000001", name: "No time" },
      { id: "40003000002", name: "Bad time", viewedAt: "yesterday" },
      null,
      "x",
    ],
  });
  assert.deepEqual(parseRecentCompanies(raw), [
    { id: "40003900008", name: "AS X", viewedAt: 9 },
    { id: "40003900011", name: "Testtel", viewedAt: 5 },
  ]);
});

test("extra stored fields are dropped", () => {
  const raw = JSON.stringify({
    items: [{ id: "40003900011", name: "Testtel", viewedAt: 5, person: "x" }],
  });
  assert.deepEqual(parseRecentCompanies(raw), [
    { id: "40003900011", name: "Testtel", viewedAt: 5 },
  ]);
});

test("last-view labels are short Latvian phrases", () => {
  const now = new Date(2026, 9, 9, 14, 30).getTime();
  const at = (...parts) => new Date(...parts).getTime();
  assert.equal(recentViewLabel(now - 20_000, now), "tikko");
  assert.equal(recentViewLabel(now + 60_000, now), "tikko");
  assert.equal(recentViewLabel(now - 5 * 60_000, now), "pirms 5 min");
  assert.equal(recentViewLabel(at(2026, 9, 9, 9, 5), now), "šodien 09:05");
  assert.equal(recentViewLabel(at(2026, 9, 8, 23, 59), now), "vakar 23:59");
  assert.equal(recentViewLabel(at(2026, 9, 7, 12, 0), now), "07.10.2026.");
  assert.equal(recentViewLabel(at(2025, 11, 31, 8, 0), now), "31.12.2025.");
});
