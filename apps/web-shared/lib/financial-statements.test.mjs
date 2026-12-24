import assert from "node:assert/strict";
import test from "node:test";
import { statementGroups } from "./financial-statements.ts";

const report = (raw, scale = "ONES") => ({
  raw: { metadata: { rounded_to_nearest: scale }, ...raw },
});
const rows = (value, kind) =>
  statementGroups(value, kind).flatMap((g) => g.rows);

test("published zeroes remain visible while missing values and source IDs do not", () => {
  const result = rows(
    report({
      balance: { cash: 0, equity: null, fixed_assets: 120, file_id: 999 },
    }),
    "balance",
  );
  assert.deepEqual(
    result.map((r) => [r.key, r.value]),
    [
      ["fixed_assets", 120],
      ["cash", 0],
    ],
  );
});

test("thousands are converted once, preserving losses and decimals", () => {
  const result = rows(
    report({ income: { net_income: -12.75, net_turnover: 100 } }, "THOUSANDS"),
    "income",
  );
  assert.equal(result.find((r) => r.key === "net_income").value, -12750);
  assert.equal(result.find((r) => r.key === "net_turnover").value, 100000);
});

test("unknown or missing scales never produce misleading monetary values", () => {
  for (const scale of [null, "", "UNRECOGNIZED"]) {
    assert.deepEqual(
      rows(report({ balance: { total_assets: 500 } }, scale), "balance"),
      [],
    );
  }
});

test("cash-flow methods remain separate and empty reports produce no groups", () => {
  assert.deepEqual(statementGroups(report({ cash_flow: {} }), "cash_flow"), []);
  const result = statementGroups(
    report({
      cash_flow: {
        cfo_dm_net_operating_cash_flow: 0,
        cfo_im_net_operating_cash_flow: 12,
        cff_net_financing_cash_flow: -5,
        at_end_of_year: 7,
      },
    }),
    "cash_flow",
  );
  assert.equal(result.length, 4);
  assert.equal(result[0].rows[0].value, 0);
  assert.equal(result[1].rows[0].value, 12);
  assert.equal(result[2].rows[0].value, -5);
});
