import { test } from "node:test";
import assert from "node:assert/strict";
import {
  eventFacts,
  eventRole,
  eventSubject,
  groupByYear,
  partyHref,
  shortDay,
  timelineRows,
  bundleTitle,
  sharedDateLabel,
} from "../lib/chronology.ts";

const base = {
  id: "x",
  type: "officer",
  category: "people",
  label: "Amatpersona",
  date: "2019-07-11",
  date_kind: "registered",
  date_label: "Reģistrēts",
  other_dates: [],
  party: null,
  role: null,
  detail: null,
  flow: null,
  shares: null,
  votes: null,
  amount: null,
  currency: null,
  source: { table: "officers", record_id: "1" },
};
const event = (changes) => ({ ...base, ...changes });

test("events group into consecutive years without reordering", () => {
  const groups = groupByYear([
    event({ id: "a", date: "2019-07-11" }),
    event({ id: "b", date: "2019-01-02" }),
    event({ id: "c", date: "2017-04-25" }),
  ]);
  assert.deepEqual(
    groups.map((g) => [g.year, g.items.map((i) => i.id)]),
    [
      [2019, ["a", "b"]],
      [2017, ["c"]],
    ],
  );
  assert.deepEqual(groupByYear([]), []);
});

test("a day is shortened because the year is the group heading", () => {
  assert.equal(shortDay("2026-05-30"), "30.05.");
  assert.equal(shortDay("1999-01-13"), "13.01.");
});

test("holdings are worded as published, with other dates labelled", () => {
  const member = event({
    type: "member",
    shares: 11382,
    amount: 1,
    currency: "EUR",
    date_kind: "effective",
    other_dates: [
      { kind: "registered", label: "Reģistrēts", date: "2017-05-02" },
    ],
  });
  assert.deepEqual(eventFacts(member), [
    "11\u00a0382 daļas",
    "nominālvērtība 1 EUR",
    "reģistrēts 02.05.2017.",
  ]);
  const stock = event({ type: "stockholder", shares: 1, votes: 1 });
  assert.deepEqual(eventFacts(stock), ["1 akcija", "1 balss"]);
  // An unknown holding stays unknown rather than becoming zero.
  assert.deepEqual(eventFacts(event({ type: "member" })), []);
  // So does a published zero, as for shares kept with a depository.
  assert.deepEqual(
    eventFacts(event({ type: "stockholder", shares: 0, votes: 0 })),
    [],
  );
});

test("register subjects and details go to the right line", () => {
  assert.equal(
    eventSubject(
      event({
        type: "capital",
        detail: "Apmaksātais pamatkapitāls",
        amount: 11382,
        currency: "EUR",
      }),
    ),
    "Apmaksātais pamatkapitāls 11\u00a0382 EUR",
  );
  assert.equal(
    eventSubject(event({ type: "name_change", detail: 'SIA "Vecais"' })),
    'SIA "Vecais"',
  );
  assert.deepEqual(
    eventFacts(event({ type: "name_change", detail: 'SIA "Vecais"' })),
    [],
  );
  assert.deepEqual(
    eventFacts(
      event({
        type: "insolvency_ended",
        role: "Maksātnespējas process",
        detail: "pabeigta bankrota procedūra",
      }),
    ),
    ["Maksātnespējas process", "pabeigta bankrota procedūra"],
  );
  // The VAT number is not repeated as a detail.
  assert.deepEqual(
    eventFacts(event({ type: "vat_registered", detail: "40003900008" })),
    [],
  );
});

test("links reuse company pages and existing person references only", () => {
  assert.equal(
    partyHref({
      name: "SIA X",
      kind: "entity",
      registration_number: "40003900008",
      person_ref: null,
    }),
    "/company/40003900008",
  );
  assert.equal(
    partyHref({
      name: "Jānis",
      kind: "person",
      registration_number: null,
      person_ref: "officers:40003900008:91704757",
    }),
    "/person/officers%3A40003900008%3A91704757",
  );
  assert.equal(
    partyHref({
      name: "Foreign Ltd",
      kind: "entity",
      registration_number: null,
      person_ref: null,
    }),
    null,
  );
  assert.equal(partyHref(null), null);
});

test("a role is shown only next to its holder", () => {
  const party = {
    name: "A",
    kind: "person",
    registration_number: null,
    person_ref: null,
  };
  assert.equal(
    eventRole(event({ party, role: "Valdes loceklis" })),
    "Valdes loceklis",
  );
  assert.equal(
    eventRole(event({ role: "Tiesiskās aizsardzības process" })),
    null,
  );
});

test("long same-day runs of one type collapse, everything else stays", () => {
  const holders = Array.from({ length: 5 }, (_, i) =>
    event({ id: `s${i}`, type: "stockholder", date: "2024-12-13" }),
  );
  const rows = timelineRows([
    event({ id: "o1", date: "2024-12-13" }),
    ...holders,
    event({ id: "o2", date: "2024-12-13" }),
    event({ id: "m1", type: "member", date: "2024-12-01" }),
    event({ id: "m2", type: "member", date: "2024-12-01" }),
  ]);
  assert.deepEqual(
    rows.map((r) =>
      r.kind === "bundle" ? `bundle:${r.events.length}` : r.event.id,
    ),
    ["o1", "bundle:5", "o2", "m1", "m2"],
  );
  assert.equal(bundleTitle(holders), "Akcionāri: 5 ieraksti");
  assert.equal(sharedDateLabel(holders), "Reģistrēts");
  assert.equal(
    sharedDateLabel([...holders, event({ date_label: "Spēkā no" })]),
    null,
  );
});
