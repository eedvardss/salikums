import { test } from "node:test";
import assert from "node:assert/strict";
import {
  addCompanies,
  createList,
  defaultListName,
  deleteList,
  exportFilename,
  importedCompanies,
  importedListName,
  listsWith,
  listText,
  parseCsv,
  parseSavedLists,
  removeCompany,
  renameList,
  savedListSize,
  savedListsLimit,
  savedNoteLimit,
  serializeSavedLists,
  setNote,
  toCsv,
  withSavedColumns,
} from "../lib/saved-lists.ts";

const tet = { id: "40003900011", name: 'SIA "Testtel"' };
const rimi = { id: "40003900012", name: 'SIA "Paraugveikals"' };

function made(name = "Partneri") {
  const result = createList([], name, 1000, "list-1");
  assert.equal(result.ok, true);
  return result.lists;
}

test("a new list gets the given or a free default name", () => {
  assert.equal(made()[0].name, "Partneri");
  const unnamed = createList([], "   ", 1000, "a");
  assert.equal(unnamed.lists[0].name, "Mans saraksts");
  assert.equal(defaultListName(unnamed.lists), "Saraksts 2");
  const long = createList([], "x".repeat(200), 1000, "b");
  assert.equal(long.lists[0].name.length, 80);
});

test("lists are capped", () => {
  let lists = [];
  for (let index = 0; index < savedListsLimit; index++)
    lists = createList(lists, `L${index}`, 1000, `id-${index}`).lists;
  assert.deepEqual(createList(lists, "one more", 1000, "x"), {
    ok: false,
    reason: "lists_full",
  });
});

test("companies are added once, in order, and a list holds at most 50", () => {
  let lists = made();
  lists = addCompanies(lists, "list-1", [tet, rimi, tet], 2000).lists;
  lists = addCompanies(lists, "list-1", [rimi], 3000).lists;
  assert.deepEqual(
    lists[0].companies.map(({ id, addedAt }) => [id, addedAt]),
    [
      [tet.id, 2000],
      [rimi.id, 2000],
    ],
  );
  const many = Array.from({ length: savedListSize - 1 }, (_, index) => ({
    id: String(40000000000 + index),
    name: `C${index}`,
  }));
  assert.deepEqual(addCompanies(lists, "list-1", many, 4000), {
    ok: false,
    reason: "list_full",
  });
  assert.equal(
    addCompanies(lists, "list-1", many.slice(1), 4000).lists[0].companies
      .length,
    savedListSize,
  );
  assert.deepEqual(addCompanies(lists, "nope", [tet], 1), {
    ok: false,
    reason: "missing",
  });
});

test("invalid companies are skipped, an existing note is never erased", () => {
  let lists = made();
  lists = addCompanies(
    lists,
    "list-1",
    [{ id: "<script>", name: "x" }, { id: "40003900011", name: "  " }, tet],
    1,
  ).lists;
  assert.deepEqual(
    lists[0].companies.map((entry) => entry.id),
    [tet.id],
  );
  lists = setNote(lists, "list-1", tet.id, "  zvanīt  \r\n\r\n\r\nrīt ").lists;
  assert.equal(lists[0].companies[0].note, "zvanīt\n\nrīt");
  lists = addCompanies(lists, "list-1", [{ ...tet, note: "" }], 5).lists;
  assert.equal(lists[0].companies[0].note, "zvanīt\n\nrīt");
  lists = setNote(lists, "list-1", tet.id, "x".repeat(900)).lists;
  assert.equal(lists[0].companies[0].note.length, savedNoteLimit);
  assert.equal(setNote(lists, "list-1", rimi.id, "a").ok, false);
});

test("rename, remove, delete and membership", () => {
  let lists = made();
  lists = createList(lists, "Otrs", 1000, "list-2").lists;
  lists = addCompanies(lists, "list-1", [tet], 1).lists;
  lists = addCompanies(lists, "list-2", [tet, rimi], 1).lists;
  assert.deepEqual(listsWith(lists, tet.id), ["list-1", "list-2"]);
  lists = removeCompany(lists, "list-2", tet.id).lists;
  assert.deepEqual(listsWith(lists, tet.id), ["list-1"]);
  assert.equal(renameList(lists, "list-1", "  ").ok, false);
  lists = renameList(lists, "list-1", " Jauns  vārds ").lists;
  assert.equal(lists[0].name, "Jauns vārds");
  lists = deleteList(lists, "list-1").lists;
  assert.deepEqual(
    lists.map((item) => item.id),
    ["list-2"],
  );
  assert.equal(deleteList(lists, "list-1").ok, false);
});

test("storage round-trips and damaged or foreign data is dropped", () => {
  let lists = addCompanies(made(), "list-1", [tet], 7).lists;
  lists = setNote(lists, "list-1", tet.id, "piezīme").lists;
  assert.deepEqual(parseSavedLists(serializeSavedLists(lists)), lists);
  for (const raw of [null, "", "{", "[]", "null", '{"lists":{}}', "42"])
    assert.deepEqual(parseSavedLists(raw), []);
  const stored = JSON.stringify({
    lists: [
      {
        id: "ok",
        name: "A",
        createdAt: 1,
        companies: [
          { id: tet.id, name: "Testtel", addedAt: 5, note: 3, extra: "x" },
          { id: tet.id, name: "dup", addedAt: 6 },
          { id: "bad id", name: "x", addedAt: 5 },
          { id: rimi.id, name: "Paraugveikals", addedAt: -1 },
        ],
      },
      { id: "ok", name: "duplicate id", createdAt: 1, companies: [] },
      { id: "no-name", name: " ", createdAt: 1, companies: [] },
      { id: "no-companies", name: "B", createdAt: 1 },
      "text",
    ],
  });
  assert.deepEqual(parseSavedLists(stored), [
    {
      id: "ok",
      name: "A",
      createdAt: 1,
      companies: [{ id: tet.id, name: "Testtel", addedAt: 5, note: "" }],
    },
  ]);
});

test("CSV parsing handles quotes, separators and line breaks", () => {
  const rows = parseCsv('﻿a,b,c\r\n1,"x, ""y""",\r\n"multi\nline",2,3\n');
  assert.deepEqual(rows, [
    ["a", "b", "c"],
    ["1", 'x, "y"', ""],
    ["multi\nline", "2", "3"],
  ]);
  assert.deepEqual(parseCsv(toCsv(rows)), rows);
});

const screeningCsv =
  "﻿line,input,resolution,registration_number,name,legal_address\r\n" +
  `1,${tet.id},registration_number,${tet.id},"SIA ""Testtel""","Rīga, Dzirnavu iela 105"\r\n` +
  "2,40000000001,not_found,,,\r\n";

test("the export appends list name, saved day and optionally notes", () => {
  let lists = made("=Partneri");
  const added = new Date(2026, 9, 9, 15).getTime();
  lists = addCompanies(lists, "list-1", [tet], added).lists;
  lists = setNote(lists, "list-1", tet.id, '-zvanīt, "steidzami"').lists;
  const withNotes = withSavedColumns(screeningCsv, lists[0], true);
  assert.ok(withNotes.startsWith("﻿"));
  const rows = parseCsv(withNotes);
  assert.deepEqual(rows[0].slice(-3), ["saved_list", "saved_on", "note"]);
  assert.deepEqual(rows[1].slice(-4), [
    "Rīga, Dzirnavu iela 105",
    "'=Partneri",
    "2026-10-09",
    '\'-zvanīt, "steidzami"',
  ]);
  assert.deepEqual(rows[2].slice(-3), ["'=Partneri", "", ""]);
  const without = parseCsv(withSavedColumns(screeningCsv, lists[0], false));
  assert.deepEqual(without[0].slice(-2), ["saved_list", "saved_on"]);
  assert.equal(without[1].length, 8);
});

test("an exported file imports back with names, notes and days", () => {
  let lists = made("Būvnieki");
  lists = addCompanies(
    lists,
    "list-1",
    [tet],
    new Date(2026, 0, 2).getTime(),
  ).lists;
  lists = setNote(lists, "list-1", tet.id, "-a, b").lists;
  const file = withSavedColumns(screeningCsv, lists[0], true);
  const imported = importedCompanies(file);
  assert.equal(importedListName(file), "Būvnieki");
  assert.deepEqual(
    imported.map(({ id, name, note }) => [id, name, note]),
    [
      [tet.id, 'SIA "Testtel"', "-a, b"],
      ["40000000001", null, ""],
    ],
  );
  assert.equal(new Date(imported[0].addedAt).getDate(), 2);
});

test("other files contribute the registration numbers they contain", () => {
  assert.deepEqual(
    importedCompanies(
      "Nosaukums;Nr\nTet;LV40003900011\nX;40003900011\nY;123456789\nphone 37120000000000",
    ).map((entry) => entry.id),
    ["40003900011", "123456789"],
  );
  assert.equal(importedListName("a,b\n1,2"), "");
});

test("filenames are ASCII and carry year and snapshot day", () => {
  assert.equal(
    exportFilename("Būvnieki / Rīga", 2025, "2026-10-01T08:00:00Z"),
    "saraksts-buvnieki-riga-2025-dati-2026-10-01.csv",
  );
  assert.equal(exportFilename("???", null, null), "saraksts-saraksts.csv");
});

test("copied text is one tab-separated company per line", () => {
  const lists = addCompanies(made(), "list-1", [tet, rimi], 1).lists;
  assert.equal(
    listText(lists[0], new Map([[tet.id, "Testtel (live)"]])),
    `${tet.id}\tTet (live)\n${rimi.id}\t${rimi.name}`,
  );
});
