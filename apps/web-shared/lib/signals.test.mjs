import assert from "node:assert/strict";
import test from "node:test";
import { companySignals } from "./signals.ts";

const suspended = (fields) => ({
  sections: [
    {
      id: "pdb_saimndarbibaaptureta_odata",
      rows: [{ Aizliegts_veikt_darijumus_no: "02.01.2026", ...fields }],
    },
  ],
});
const keys = (fields) =>
  companySignals(suspended(fields), undefined, null, "2026-06-15").map(
    ({ key }) => key,
  );

test("a VID suspension warns only while it lasts", () => {
  assert.deepEqual(keys({}), ["suspension"]);
  assert.deepEqual(keys({ Aizliegts_veikt_darijumus_no: "16.06.2026" }), []);
  for (const field of [
    "Aizliegts_veikt_darijumus_lidz",
    "Lemuma_par_atjaunosanu_datums",
  ]) {
    assert.deepEqual(keys({ [field]: "14.06.2026" }), []);
    assert.deepEqual(keys({ [field]: "16.06.2026" }), ["suspension"]);
  }
});
