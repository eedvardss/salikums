import assert from "node:assert/strict";
import test from "node:test";
import { companyFacts, factsText } from "./company-facts.ts";

const company = {
  registration_number: "40003000000",
  name: "SIA Piemērs",
  status: "active",
  address: "Rīga, Brīvības iela 1",
  registered_on: "2001-02-03",
  legal_form: "SIA",
  register: "Komercreģistrs",
  sepa: "LV00ZZZ40003000000",
};

test("register details keep their order, dates in Latvian form", () => {
  assert.deepEqual(companyFacts(company, null), [
    ["Pilns nosaukums", "SIA Piemērs"],
    ["Reģistrācijas numurs", "40003000000"],
    ["Juridiskā forma", "SIA"],
    ["Reģistrēts", "03.02.2001."],
    ["Juridiskā adrese", "Rīga, Brīvības iela 1"],
    ["Reģistrs", "Komercreģistrs"],
    ["SEPA identifikators", "LV00ZZZ40003000000"],
  ]);
});

test("VAT lines follow the number; exclusion only when stated", () => {
  const vat = {
    number: "LV40003000000",
    active: true,
    registered_on: "2002-01-01",
    excluded_on: null,
  };
  const labels = (facts) => facts.map(([label]) => label);
  assert.deepEqual(labels(companyFacts(company, vat)).slice(2, 4), [
    "PVN numurs",
    "PVN reģistrēts",
  ]);
  const excluded = companyFacts(company, { ...vat, excluded_on: "2020-05-06" });
  assert.deepEqual(excluded[4], ["PVN izslēgts", "06.05.2020."]);
});

test("termination always shows; closing only with an ISO date", () => {
  const ended = companyFacts(
    { ...company, terminated_on: "2023-01-02", closed_on: "slēgts" },
    null,
  );
  assert.deepEqual(ended.at(-1), ["Darbība izbeigta", "02.01.2023."]);
  const closed = companyFacts({ ...company, closed_on: "2024-07-08" }, null);
  assert.deepEqual(closed.at(-1), ["Slēgts", "08.07.2024."]);
});

test("copied text shows a dash for a missing value", () => {
  assert.equal(
    factsText([
      ["A", "1"],
      ["B", null],
      ["C", ""],
    ]),
    "A: 1\nB: —\nC: —",
  );
});
