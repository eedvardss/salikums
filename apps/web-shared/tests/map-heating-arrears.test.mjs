import { test } from "node:test";
import assert from "node:assert/strict";
import { heatingNote, overdueNote } from "../lib/map-heating-arrears.ts";

const list = {
  provider: "Rīgas Siltums",
  status: "not-listed",
  asOf: "2026-12-01",
  sourceUrl: "https://www.rs.lv/paradi.pdf",
  checkedAt: "2026-12-30T05:00:00+00:00",
  checkOverdue: false,
  unplacedRows: 12,
};

test("a building with an amount needs no note, nor does an address outside Rīga", () => {
  assert.equal(heatingNote({ ...list, status: "listed" }), null);
  assert.equal(heatingNote(null), null);
  assert.equal(heatingNote(undefined), null);
});

test("a missing building is unknown, not 0 €, with the list's date and unmatched rows", () => {
  const note = heatingNote(list);
  assert.match(note.headline, /nezināms, nevis 0 €/);
  assert.match(note.caption, /uz 01\.12\.2026/);
  assert.match(note.paragraphs.join(" "), /vienai ēkai \(12\)/);
  assert.equal(note.sourceUrl, list.sourceUrl);
  assert.doesNotMatch(
    heatingNote({ ...list, unplacedRows: 0 }).paragraphs.join(" "),
    /piesaistīt/,
  );
});

test("no loaded list says so instead of staying silent", () => {
  const note = heatingNote({
    provider: "Rīgas Siltums",
    status: "unavailable",
  });
  assert.match(note.headline, /nav pieejami/);
  assert.match(note.paragraphs[0], /nenozīmē, ka parāda nav/);
});

test("a list that could not be checked for days says when it last was", () => {
  assert.equal(overdueNote(list), "");
  assert.match(overdueNote({ ...list, checkOverdue: true }), /30\.12\.2026/);
});
