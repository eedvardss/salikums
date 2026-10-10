import { test } from "node:test";
import assert from "node:assert/strict";
import {
  aidFacts,
  institutionTitle,
  programmeTitle,
  projectTitle,
  yearBars,
} from "../lib/state-aid.ts";

const item = (values = {}) => ({
  id: "fm:deminimis:abc",
  assigned_on: "2025-03-01",
  listed_until: "2027-12-31",
  institution: 'AS "Attīstības finanšu institūcija Altum"',
  institution_short: "ALTUM",
  programme: "Aizdevumu garantijas",
  project: "Aizdevumu garantijas",
  amount: 1200,
  currency: "EUR",
  instrument: "Galvojums/garantija",
  regulation_code: "2023/2831",
  regulation: "Vispārējā tautsaimniecība",
  ...values,
});

test("the provider shows its short name first and its full name as published", () => {
  assert.equal(
    institutionTitle(item()),
    'ALTUM · AS "Attīstības finanšu institūcija Altum"',
  );
  assert.equal(
    institutionTitle(
      item({ institution: "Cēsu novada pašvaldība", institution_short: null }),
    ),
    "Cēsu novada pašvaldība",
  );
});

test("a project title is shown only when it differs from the programme", () => {
  assert.equal(projectTitle(item()), null);
  assert.equal(
    projectTitle(item({ project: "Apgrozāmie līdzekļi" })),
    "Apgrozāmie līdzekļi",
  );
  assert.equal(projectTitle(item({ project: null })), null);
  assert.equal(programmeTitle(null), "Programma nav norādīta");
});

test("instrument and regulation read as plain Latvian without list codes", () => {
  assert.deepEqual(aidFacts(item()), [
    "Galvojums/garantija",
    "Regula 2023/2831 (vispārējā tautsaimniecība)",
  ]);
  assert.deepEqual(
    aidFacts(
      item({ instrument: null, regulation_code: null, regulation: "Cits" }),
    ),
    ["Cits"],
  );
});

test("year bars run oldest first and are sized against the largest year", () => {
  const bars = yearBars([
    { year: 2025, records: 3, amount: 1000 },
    { year: 2023, records: 1, amount: 250 },
    { year: 2024, records: 1, amount: 0 },
  ]);
  assert.deepEqual(
    bars.map((b) => b.year),
    [2023, 2024, 2025],
  );
  assert.deepEqual(
    bars.map((b) => b.width),
    [25, 0, 100],
  );
  assert.deepEqual(yearBars([]), []);
});
