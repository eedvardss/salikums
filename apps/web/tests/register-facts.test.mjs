import { test } from "node:test";
import assert from "node:assert/strict";
import {
  currentMinWage,
  factCount,
  factLine,
  factPeriod,
  registerHighlights,
  statusLine,
} from "../lib/register-facts.ts";
import { eventFacts } from "../lib/chronology.ts";

// lv-LV groups thousands with a no-break space.
const plain = (value) => value.replace(/\s/g, " ");

const fact = (family, values = {}) => ({
  id: `${family}:${Math.random()}`,
  family,
  record_number: "1",
  subject_name: "SIA A",
  role: null,
  event_on: null,
  start_on: null,
  end_on: null,
  status: null,
  status_label: null,
  title: null,
  amount: null,
  currency: null,
  url: null,
  details: {},
  in_latest: true,
  source: `x:${family}`,
  ...values,
});

const source = (family) => ({
  key: `x:${family}`,
  register: "x",
  family,
  title: "Datu kopa",
  publisher: "VID",
  dataset_url: "https://data.gov.lv/dati/dataset/x",
  licence_id: "CC0-1.0",
  source_modified_at: "2026-09-25T03:00:31+00:00",
  acquired_at: "2026-10-09T20:05:58+00:00",
  published_at: "2026-10-09T20:05:58+00:00",
  row_count: 1,
  labels: {},
});

const overview = (items) => ({
  available: true,
  counts: {},
  items,
  sources: ["min_wage", "blacklist", "decisions", "commitments"].map(source),
});

test("a whole calendar month reads as MM.YYYY, other periods as dates", () => {
  assert.equal(factPeriod("2026-07-01", "2026-07-31"), "07.2026");
  assert.equal(factPeriod("2024-02-01", "2024-02-29"), "02.2024");
  assert.equal(
    factPeriod("2026-07-01", "2026-07-15"),
    "01.07.2026.–15.07.2026.",
  );
  assert.equal(factPeriod(null, null), "");
});

test("only the newest published VID list counts as a current minimum-wage listing", () => {
  const old = fact("min_wage", {
    start_on: "2026-08-01",
    end_on: "2026-08-31",
    in_latest: false,
  });
  const current = fact("min_wage", {
    start_on: "2026-07-01",
    end_on: "2026-07-31",
  });
  assert.equal(currentMinWage([old, current]), current);
  assert.equal(currentMinWage([old]), null);
  const highlights = registerHighlights(overview([old]));
  assert.deepEqual(highlights, []);
});

test("highlights keep a fixed order, dates and fines as published", () => {
  const items = [
    fact("decisions", {
      event_on: "2025-02-10",
      title: "Patērētāju tiesību pārkāpumi",
      amount: 285000,
      currency: "EUR",
      details: { reference: "4-pk" },
      status_label: "Pārsūdzēts",
    }),
    fact("blacklist", {
      event_on: "2026-06-16",
      details: { reference: "2026/167-psrk" },
    }),
    fact("blacklist", { event_on: "2026-06-10" }),
    fact("min_wage", { start_on: "2026-07-01", end_on: "2026-07-31" }),
    fact("complaints", { event_on: "2026-01-01" }),
  ];
  const highlights = registerHighlights(overview(items));
  assert.deepEqual(
    highlights.map((h) => [h.family, h.period]),
    [
      ["min_wage", "07.2026"],
      ["blacklist", "16.06.2026."],
      ["decisions", "10.02.2025."],
    ],
  );
  assert.match(highlights[1].text, /nav izpildīti 2 Patērētāju/);
  assert.equal(
    plain(highlights[2].text),
    "PTAC lēmums: patērētāju tiesību pārkāpumi; soda nauda 285 000 EUR",
  );
  assert.equal(highlights[0].source.publisher, "VID");
  assert.equal(
    plain(factLine(highlights[2].items[0])),
    "10.02.2025. · Nr. 4-pk · Patērētāju tiesību pārkāpumi · Pārsūdzēts · soda nauda 285 000 EUR",
  );
  // No verdict vocabulary in the wording.
  for (const h of highlights)
    assert.doesNotMatch(
      `${h.text} ${h.explanation}`,
      /krāp|negodīg|riskant|aizdomīg/i,
    );
});

test("nothing is highlighted when the facts are not imported", () => {
  assert.deepEqual(registerHighlights(null), []);
  assert.deepEqual(
    registerHighlights({
      available: false,
      counts: {},
      items: [],
      sources: [],
    }),
    [],
  );
  assert.equal(factCount({ counts: { blacklist: 2, complaints: 3 } }), 5);
  assert.equal(factCount(undefined), 0);
});

test("statuses carry their own date", () => {
  assert.equal(
    statusLine(
      fact("public_benefit", {
        status: "active",
        status_label: "Spēkā esošs",
        start_on: "2007-07-19",
      }),
    ),
    "Spēkā esošs kopš 19.07.2007.",
  );
  assert.equal(
    statusLine(
      fact("public_benefit", {
        status: "revoked",
        status_label: "Atņemts",
        end_on: "2019-03-20",
      }),
    ),
    "Atņemts 20.03.2019.",
  );
});

test("chronology shows a PTAC fine next to the decision", () => {
  const facts = eventFacts({
    type: "ptac_decision",
    detail: "Patērētāju tiesību pārkāpumi · Nr. 15-pk",
    amount: 5000.5,
    currency: "EUR",
    role: null,
    other_dates: [],
  });
  assert.deepEqual(facts.map(plain), [
    "Patērētāju tiesību pārkāpumi · Nr. 15-pk",
    "soda nauda 5000,5 EUR",
  ]);
});
