import { test } from "node:test";
import assert from "node:assert/strict";
import { parseMarketContext } from "../lib/map-market.ts";
import { parseCadastralProfile } from "../lib/map-cadastral-profile.ts";

function market(overrides = {}) {
  return {
    kind: "land",
    useCode: "0601",
    radiusM: 1000,
    period: { from: "2023-10-02", to: "2026-10-02" },
    count: 5,
    limited: false,
    statistics: {
      medianPriceM2: 30,
      middleHalfLowM2: 20,
      middleHalfHighM2: 40,
      medianAmount: 40000,
    },
    items: [],
    source: { url: "https://untrusted.invalid", modifiedAt: "2026-09-10" },
    excluded: { ownershipOrBundle: 0, duplicateRows: 0, invalid: 0 },
    ...overrides,
  };
}

test("market parser rejects response from another category or filter", () => {
  assert.throws(() => parseMarketContext(market(), "house", "0601"));
  assert.throws(() => parseMarketContext(market(), "land", "0101"));
});

test("market parser does not render estimates from sparse or truncated samples", () => {
  assert.throws(() => parseMarketContext(market({ count: 4 }), "land", "0601"));
  assert.throws(() =>
    parseMarketContext(market({ limited: true }), "land", "0601"),
  );
  assert.equal(
    parseMarketContext(market({ count: 4, statistics: null }), "land", "0601")
      .statistics,
    null,
  );
  assert.equal(
    parseMarketContext(market(), "land", "0601").source.url,
    "https://data.gov.lv/dati/dataset/darijumi-ar-zemes-vienibam",
  );
});

test("cadastral response keeps fiscal/universal distinct and rejects stale identity", () => {
  const profile = {
    kind: "parcel",
    reference: "12345678901",
    facts: { areaM2: 1000, floors: null, ownerName: "unrelated" },
    values: [
      { kind: "fisc", amount: 10000, date: "2026-01-01", description: "" },
      { kind: "univ", amount: 30000, date: "2025-01-01", description: "" },
    ],
    sources: [],
    unavailable: [],
  };
  const result = parseCadastralProfile(profile, "parcel", "12345678901");
  assert.deepEqual(
    result.values.map((v) => v.amount),
    [10000, 30000],
  );
  assert.deepEqual(result.facts, { areaM2: 1000 });
  assert.throws(() => parseCadastralProfile(profile, "parcel", "98765432109"));
  assert.throws(() =>
    parseCadastralProfile(
      { ...profile, values: [{ ...profile.values[0], kind: "prog" }] },
      "parcel",
      "12345678901",
    ),
  );
});
