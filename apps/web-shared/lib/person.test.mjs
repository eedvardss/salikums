import assert from "node:assert/strict";
import test from "node:test";
import {
  activeCountText,
  companyHistory,
  companyNames,
  peopleSearchHref,
} from "./person.ts";

test("the way back to the people search keeps the query", () => {
  assert.equal(peopleSearchHref(""), "/people");
  assert.equal(peopleSearchHref("Vārds U"), "/people?q=V%C4%81rds%20U");
});

test("company names end with the number of unlisted ones", () => {
  const companies = [{ name: "SIA Izdoma1" }, { name: "SIA Izdoma2" }];
  assert.equal(companyNames(companies, 2), "SIA Izdoma1 · SIA Izdoma2");
  assert.equal(companyNames(companies, 5), "SIA Izdoma1 · SIA Izdoma2 · +3");
});

test("active companies are counted unless all are active", () => {
  const text = (company_count, active_company_count) =>
    activeCountText({ company_count, active_company_count });
  assert.equal(text(3, 3), " (visi aktīvi)");
  assert.equal(text(1, 1), " (aktīvs)");
  assert.equal(text(3, 2), " · 2 aktīvi");
});

test("company history lists names first and tells when it is cut", () => {
  const empty = {
    former_names: [],
    former_name_count: 0,
    reorganizations: [],
    reorganization_count: 0,
  };
  assert.equal(companyHistory(null), null);
  assert.equal(companyHistory(empty), null);
  const history = companyHistory({
    former_names: [{ name: "SIA Izdoma1", until: "2020-02-01" }],
    former_name_count: 2,
    reorganizations: [
      {
        type: null,
        source_company_number: "1",
        target_company_number: "2",
        registered_on: null,
      },
    ],
    reorganization_count: 1,
  });
  assert.deepEqual(
    history.records.map(({ title, note }) => [title, note]),
    [
      ["SIA Izdoma1", "Nosaukums līdz 01.02.2020."],
      ["Reorganizācija · 1 → 2", ""],
    ],
  );
  assert.equal(history.truncated, true);
});
