import assert from "node:assert/strict";
import test from "node:test";
import {
  compareTargets,
  countsSummary,
  entryBlock,
  entryKey,
  parseEntries,
  recordDetails,
  registrationNumber,
  sanctionDetails,
  screeningCounts,
  splitCells,
  uniqueEntries,
  urlEntries,
  withRepeats,
} from "./screening.ts";

test("registration numbers accept spaces, dashes and an LV prefix", () => {
  assert.equal(registrationNumber("LV40003900008"), "40003900008");
  assert.equal(registrationNumber("4000 390 0008"), "40003900008");
  assert.equal(registrationNumber("000900229"), "000900229");
  assert.equal(registrationNumber("1234567890"), null);
  assert.equal(registrationNumber("Paraugenergo"), null);
});

test("lines split on tabs, semicolons or commas, honouring CSV quotes", () => {
  assert.deepEqual(splitCells("Paraugenergo\t40003900008\t"), [
    "Paraugenergo",
    "40003900008",
  ]);
  assert.deepEqual(splitCells('"SIA ""Kurši, Ltd""";40003900008'), [
    'SIA "Kurši, Ltd"',
    "40003900008",
  ]);
  assert.deepEqual(splitCells("Paraugveikals, Testveikals Latvija"), [
    "Paraugveikals",
    "Testveikals Latvija",
  ]);
  // A written legal form after a comma stays with its name.
  assert.deepEqual(splitCells("Paraugenergo, AS, Rīgas Ūdens, SIA"), [
    "Paraugenergo, AS",
    "Rīgas Ūdens, SIA",
  ]);
  assert.deepEqual(splitCells('SIA "Testtel"'), ['SIA "Testtel"']);
});

test("a row with registration numbers is one company per number", () => {
  assert.deepEqual(
    parseEntries(
      "Paraugenergo\t40003900008\nRimi Latvia\n\n40103900008, LV40003900010\n",
    ),
    ["40003900008", "Paraugveikals", "40103900008", "LV40003900010"],
  );
});

test("a file header row is dropped, pasted first lines are kept", () => {
  const file = "﻿Nosaukums;Reģ. nr.\nLatvenergo;40003900008\nTet;40003900010\n";
  assert.deepEqual(parseEntries(file, true), ["40003900008", "40003900010"]);
  assert.deepEqual(parseEntries("nosaukums\nTet", true), ["Testtel"]);
  assert.deepEqual(parseEntries("Testtel\nLatvenergo", true), [
    "Testtel",
    "Paraugenergo",
  ]);
  assert.deepEqual(parseEntries("Nosaukums\nTet"), ["Nosaukums", "Testtel"]);
});

test("repeats are merged in the user's order", () => {
  assert.equal(entryKey("LV 40003900008"), entryKey("40003900008"));
  assert.equal(entryKey("„Rīgas ūdens”"), entryKey("RIGAS UDENS"));
  assert.deepEqual(
    uniqueEntries(["Testtel", "40003900008", "TESTTEL", "LV40003900008", "Paraugveikals"]),
    ["Testtel", "40003900008", "Paraugveikals"],
  );
});

test("only short lists are kept in the URL", () => {
  assert.equal(urlEntries(["Testtel", "40003900008"]), "Testtel\n40003900008");
  assert.equal(urlEntries([]), null);
  assert.equal(urlEntries(Array.from({ length: 11 }, (_, i) => `${i}`)), null);
  assert.equal(urlEntries(["x".repeat(301)]), null);
});

test("the batch limit explains itself", () => {
  assert.match(entryBlock(0), /vismaz vienu/);
  assert.equal(entryBlock(50), "");
  assert.match(entryBlock(51), /līdz 50 uzņēmumiem; sarakstā ir 51/);
});

const company = (id) => ({ registration_number: id });
const item = (line, resolution, id) => ({
  line,
  resolution,
  company: id ? company(id) : null,
  same_as_line: null,
});

test("repeats and counts follow the user's choices", () => {
  const items = withRepeats([
    item(1, "name", "40003900008"),
    item(2, "choice", "40003900008"),
    item(3, "ambiguous"),
    item(4, "not_found"),
    item(5, "invalid"),
  ]);
  assert.deepEqual(
    items.map((i) => i.same_as_line),
    [null, 1, null, null, null],
  );
  const counts = screeningCounts(items);
  assert.deepEqual(counts, {
    resolved: 2,
    ambiguous: 1,
    not_found: 1,
    invalid: 1,
  });
  assert.equal(
    countsSummary(counts),
    "2 atrasti · 1 jāizvēlas · 1 nav atrasts · 1 nederīgs",
  );
});

test("register and sanctions records keep dates and open state", () => {
  assert.equal(
    recordDetails({
      count: 2,
      latest_on: "2024-05-02",
      ended_on: null,
      open: true,
    }),
    "2× · pēdējais 02.05.2024. · beigu datums nav norādīts",
  );
  assert.equal(
    recordDetails({
      count: 1,
      latest_on: "2008-02-19",
      ended_on: "2010-09-30",
      open: false,
    }),
    "pēdējais 19.02.2008. · beidzās 30.09.2010.",
  );
  assert.equal(
    recordDetails({ count: 3, latest_on: null, ended_on: null, open: null }),
    "3×",
  );
  assert.equal(
    sanctionDetails({
      list: "OFAC SDN",
      program: "DPRK",
      position: null,
      subject_name: null,
      entry_date: "2018-10-04",
    }),
    "OFAC SDN · DPRK · iekļauts 04.10.2018.",
  );
});

test("comparison needs exactly two current-format numbers", () => {
  assert.deepEqual(compareTargets(["40003900008", "40003900010"]), [
    "40003900008",
    "40003900010",
  ]);
  assert.equal(compareTargets(["40003900008"]), null);
  assert.equal(compareTargets(["40003900008", "000900229"]), null);
});
