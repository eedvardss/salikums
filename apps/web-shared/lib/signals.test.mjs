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
const keys = (data) =>
  companySignals(data, undefined, null).map(({ key }) => key);

test("a VID suspension warns only while it lasts", () => {
  assert.deepEqual(keys(suspended({})), ["suspension"]);
  assert.deepEqual(
    keys(suspended({ Aizliegts_veikt_darijumus_lidz: "01.02.2026" })),
    [],
  );
  assert.deepEqual(
    keys(suspended({ Lemuma_par_atjaunosanu_datums: "01.02.2026" })),
    [],
  );
});
