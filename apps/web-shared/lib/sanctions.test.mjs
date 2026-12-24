import assert from "node:assert/strict";
import test from "node:test";
import {
  checkedLists,
  confirmed,
  entryFacts,
  hiddenNote,
  listCounts,
  matchLabel,
  strengthText,
} from "./sanctions.ts";

const source = {
  key: "ofac_sdn",
  title: "OFAC SDN saraksts",
  short_title: "OFAC SDN",
  publisher: "ASV Valsts kases OFAC",
  url: "https://ofac.treasury.gov/sanctions-list-service",
  licence: "ASV valdības darbs, publiskais īpašums",
  licence_url: "https://www.usa.gov/government-copyright",
  version: "2026-10-09",
  published_at: "2026-10-09T00:00:00+00:00",
  acquired_at: "2026-10-09T20:01:18+00:00",
  entries: 19416,
};

function entry(overrides = {}) {
  return {
    id: "ofac_sdn:44",
    source: "ofac_sdn",
    entry_id: "44",
    subject_type: "person",
    name: "Andris TESTBERGS",
    aliases: [],
    alias_count: 0,
    regimes: ["GLOMAG"],
    legal_reference: "GLOMAG",
    listed_on: null,
    url: "https://sanctionssearch.ofac.treas.gov/Details.aspx?id=44",
    birth_dates: ["1961-04-12"],
    nationalities: ["Latvia"],
    identifiers: [],
    details: { countries: ["Latvia"] },
    ...overrides,
  };
}

test("checked lists name each list with its own publication date", () => {
  const ur = {
    ...source,
    key: "lv_ur",
    short_title: "UR sankciju riski",
    published_at: null,
  };
  assert.equal(
    checkedLists([source, ur]),
    "OFAC SDN 09.10.2026., UR sankciju riski 09.10.2026.",
  );
});

test("identifier and UR links are confirmed; names are only possible matches", () => {
  assert.equal(
    matchLabel({ strength: "identifier" }),
    "Atbilst identifikators",
  );
  assert.equal(matchLabel({ strength: "register_link" }), "UR sasaiste");
  assert.equal(
    matchLabel({ strength: "full_name" }),
    "Iespējama vārda sakritība",
  );
  assert.ok(confirmed({ strength: "register_link" }));
  assert.ok(!confirmed({ strength: "full_name" }));
  const text = strengthText({
    strength: "full_name",
    level: "strong",
    evidence: "birth_date_matches",
    entry: entry(),
  });
  assert.equal(
    text,
    "Stipra sakritība: vārds un dzimšanas datums sakrīt. Identitāte nav apstiprināta.",
  );
  assert.match(
    strengthText({
      strength: "full_name",
      level: "medium",
      evidence: "latvian_entry",
      entry: entry(),
    }),
    /^Vidēja sakritība: nosaukums sakrīt, ierakstā norādīta saistība ar Latviju/,
  );
});

test("entry facts keep official wording and hide internal row ids", () => {
  const facts = Object.fromEntries(entryFacts(entry(), source));
  assert.equal(facts.Saraksts, "OFAC SDN saraksts (09.10.2026.)");
  assert.equal(facts["Ieraksta nr."], "44");
  assert.equal(facts["Dzimšanas datums"], "12.04.1961.");
  assert.equal(facts.Pilsonība, "Latvia");
  const fid = Object.fromEntries(
    entryFacts(
      entry({
        id: "lv_fid:subjects:abc",
        source: "lv_fid",
        entry_id: "subjects:abc",
        subject_type: "entity",
        birth_dates: [],
        identifiers: [
          {
            type: "Reģistrācijas numurs",
            number: "40008900006",
            country: "LV",
          },
        ],
        details: {
          assets: "Līdzekļi; kapitāldaļas",
          basis: "Kontrole",
          listed_name: "Petr TESTOV",
        },
      }),
    ),
  );
  assert.equal(fid["Ieraksta nr."], undefined);
  assert.equal(fid.Pilsonība, undefined);
  assert.equal(fid["Reģistrācijas nr."], "40008900006");
  assert.equal(fid["Iesaldētie līdzekļi"], "Līdzekļi; kapitāldaļas");
  assert.equal(fid["Sarakstā iekļautā persona"], "Petr TESTOV");
});

test("counts read as a short cell and hidden candidates are explained", () => {
  assert.equal(
    listCounts({ identifier: 0, register_link: 0, name: 0, hidden: 4 }),
    "Atbilstību nav",
  );
  assert.equal(
    listCounts({ identifier: 1, register_link: 2, name: 1, hidden: 0 }),
    "1 identifikators · 2 UR sasaistes · 1 iespējama vārda sakritība",
  );
  assert.equal(hiddenNote(0), "");
  assert.match(
    hiddenNote(3),
    /^3 vārda sakritības netiek rādītas: nav apstiprinoša pierādījuma/,
  );
});
