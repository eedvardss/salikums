import { test } from "node:test";
import assert from "node:assert/strict";
import {
  parsePropertyRisks,
  riskSummary,
  stateText,
} from "../lib/map-property-risks.ts";
import { fellingText, standLabel } from "../lib/map-forest-stands.ts";

const body = {
  summary: { signals: 2, clear: 4, nodata: 1 },
  rows: [
    {
      id: "heritage",
      label: "Kultūras mantojums",
      state: "signal",
      note: null,
      parts: [
        {
          label: "UNESCO pasaules mantojums",
          state: "signal",
          value: "Iekļauts UNESCO pasaules mantojuma sarakstā",
          date: "2026-09-26",
        },
        { label: "Zona", state: "clear", value: null, date: null },
      ],
      sources: [
        {
          name: "VZD",
          url: "https://data.gov.lv/x",
          licence: "CC BY 4.0",
          date: "2026-09-26",
        },
        { name: "Bez saites", url: "javascript:alert(1)", licence: null },
      ],
    },
  ],
};

test("parses rows, parts and https-only source links", () => {
  const risks = parsePropertyRisks(body);
  assert.equal(risks.rows[0].parts.length, 2);
  assert.equal(risks.rows[0].parts[1].value, null);
  assert.equal(risks.rows[0].sources[0].url, "https://data.gov.lv/x");
  assert.equal(risks.rows[0].sources[1].url, null);
});

test("rejects unknown states and malformed counts", () => {
  const bad = structuredClone(body);
  bad.rows[0].state = "danger";
  assert.throws(() => parsePropertyRisks(bad));
  assert.throws(() =>
    parsePropertyRisks({
      ...body,
      summary: { signals: -1, clear: 0, nodata: 0 },
    }),
  );
});

test("summary names signals, clear rows and rows without data", () => {
  assert.equal(
    riskSummary({ signals: 3, clear: 4, nodata: 0 }),
    "3 signāli · 4 bez atzīmēm",
  );
  assert.equal(
    riskSummary({ signals: 1, clear: 5, nodata: 2 }),
    "1 signāls · 5 bez atzīmēm · 2 bez datiem",
  );
  assert.equal(
    riskSummary({ signals: 0, clear: 7, nodata: 0 }),
    "0 signālu · 7 bez atzīmēm",
  );
  assert.equal(
    riskSummary({ signals: 11, clear: 0, nodata: 0 }).split(" ")[1],
    "signālu",
  );
});

test("covered-and-clear differs from not covered", () => {
  assert.equal(stateText("clear"), "nav konstatēts");
  assert.equal(stateText("nodata"), "nav datu šai teritorijai");
  assert.notEqual(stateText("clear"), stateText("nodata"));
});

test("felling-age wording states the compared limits", () => {
  const stand = (fellingStatus, from, to) => ({
    fellingStatus,
    fellingAge: { from, to },
  });
  assert.equal(
    fellingText(stand("reached", 81, 81)),
    "Cirtes vecums sasniegts (≥ 81 g.)",
  );
  assert.equal(
    fellingText(stand("depends", 101, 121)),
    "Cirtes vecums atkarīgs no bonitātes (101–121 g.)",
  );
  assert.equal(
    fellingText(stand("not", 71, 71)),
    "Cirtes vecums nav sasniegts (no 71 g.)",
  );
  assert.equal(
    fellingText({ fellingStatus: null, fellingAge: null }),
    "Cirtes vecums šai sugai nav noteikts",
  );
  assert.equal(standLabel({ block: "3", stand: "1.2" }), "3. kv., 1.2. nog.");
});
