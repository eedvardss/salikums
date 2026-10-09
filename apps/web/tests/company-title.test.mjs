import { test } from "node:test";
import assert from "node:assert/strict";
import {
  isNaturalPersonForm,
  splitCompanyTitle,
} from "../lib/company-title.ts";

test("individual merchants are recognised as natural-person forms", () => {
  assert.equal(isNaturalPersonForm("Individuālais komersants"), true);
  assert.equal(isNaturalPersonForm("Individuālais uzņēmums"), true);
  assert.equal(
    isNaturalPersonForm("Sabiedrība ar ierobežotu atbildību"),
    false,
  );
  assert.equal(isNaturalPersonForm(null), false);
});

test("long legal forms and quotes are moved out of the name", () => {
  assert.deepEqual(
    splitCompanyTitle('Sabiedrība ar ierobežotu atbildību "Testtel"'),
    { name: "Testtel", form: "SIA" },
  );
  assert.deepEqual(splitCompanyTitle('SIA "TESTTEL"'), {
    name: "TESTTEL",
    form: "SIA",
  });
  assert.deepEqual(splitCompanyTitle("Akciju sabiedrība „Paraugu tīkls”"), {
    name: "Paraugu tīkls",
    form: "AS",
  });
});

test("trailing abbreviations are recognised", () => {
  assert.deepEqual(splitCompanyTitle("Testo solutions IK"), {
    name: "Testo solutions",
    form: "IK",
  });
  assert.deepEqual(splitCompanyTitle("Testra Processing Equipment SIA"), {
    name: "Testra Processing Equipment",
    form: "SIA",
  });
});

test("names without a form, or only a form, are left alone", () => {
  assert.deepEqual(splitCompanyTitle('"AsTesta"'), {
    name: "AsTesta",
    form: null,
  });
  assert.deepEqual(splitCompanyTitle("SIA"), { name: "SIA", form: null });
  assert.deepEqual(splitCompanyTitle("Biedrība Testtel"), {
    name: "Biedrība Testtel",
    form: null,
  });
});
