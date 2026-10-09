import assert from "node:assert/strict";
import test from "node:test";
import {
  familyLabel,
  kindLabel,
  licenceFacts,
  sourceCaption,
  statusDate,
  statusTone,
} from "./licences.ts";

const space = (text) => text.replace(/\s/g, " ");

function licence(overrides = {}) {
  return {
    id: "ptac:debt_recovery:PA-2016-017",
    family: "debt_recovery",
    kind: "licence",
    record_number: "PA-2016-017",
    holder_name: 'SIA "Paraugfirma"',
    holder_identifier: "40000000001",
    holder_country: "LV",
    holder_address: "Brīvības iela 1, Rīga, LV-1010",
    premises_address: "Skolas iela 2, Cēsis, LV-4101",
    status: "inactive",
    status_label: "Neaktīva",
    granted_on: "2016-07-20",
    valid_until: "2019-07-19",
    suspended_on: null,
    cancelled_on: null,
    restored_on: null,
    removed_on: null,
    scope: null,
    details: [
      {
        label: "Pārlicencēšanas reģistrācijas numurs",
        value: "PA-2022-7",
        type: "text",
      },
      {
        label: "Pārlicencēšanas beigu datums",
        value: "2025-07-20",
        type: "date",
      },
    ],
    source: "ptac:debt_recovery",
    ...overrides,
  };
}

const source = {
  key: "ptac:debt_recovery",
  title: "Parāda atgūšanas pakalpojumu sniedzēji",
  publisher: "Patērētāju tiesību aizsardzības centrs",
  source_modified_at: "2026-10-09T02:02:19+02:00",
  acquired_at: "2026-10-09T12:38:58+02:00",
  labels: {
    family: "Parāda atgūšanas pakalpojumi",
    granted_on: "Licence spēkā no",
    valid_until: "Licences beigu datums",
    holder_address: "Komersanta juridiskā adrese",
    premises_address: "Pakalpojumu sniegšanas adrese",
  },
};

test("dates and attributes use the source's own column names", () => {
  assert.deepEqual(licenceFacts(licence(), source), [
    ["Licence spēkā no", "20.07.2016."],
    ["Licences beigu datums", "19.07.2019."],
    ["Pārlicencēšanas reģistrācijas numurs", "PA-2022-7"],
    ["Pārlicencēšanas beigu datums", "20.07.2025."],
    ["Komersanta juridiskā adrese", "Brīvības iela 1, Rīga, LV-1010"],
    ["Pakalpojumu sniegšanas adrese", "Skolas iela 2, Cēsis, LV-4101"],
  ]);
});

test("holder and premises addresses stay separate and absent ones are omitted", () => {
  const facts = licenceFacts(
    licence({ premises_address: null, holder_address: null, details: [] }),
    source,
  );
  assert.equal(
    facts.some(([label]) => label.includes("adrese")),
    false,
  );
});

test("published zero amounts are shown, not treated as missing", () => {
  const facts = licenceFacts(
    licence({
      details: [{ label: "Nodrošinājuma apjoms", value: 0, type: "eur" }],
    }),
    source,
  );
  assert.deepEqual(facts.map(([label, value]) => [label, space(value)]).at(2), [
    "Nodrošinājuma apjoms",
    "0 EUR",
  ]);
});

test("status wording pairs the published label with its own date", () => {
  assert.equal(statusDate(licence()), "");
  assert.equal(
    statusDate(licence({ status: "active", status_label: "Aktīva" })),
    "kopš 20.07.2016.",
  );
  assert.equal(
    statusDate(licence({ status: "cancelled", cancelled_on: "2021-01-01" })),
    "01.01.2021.",
  );
  assert.equal(
    statusDate(licence({ status: "removed", removed_on: null })),
    "",
  );
  assert.equal(statusTone("registered"), "current");
  assert.equal(statusTone("suspended"), "paused");
  assert.equal(statusTone("inactive"), "ended");
});

test("kind, family and provenance captions", () => {
  assert.equal(kindLabel("registration"), "Reģistrācija");
  assert.equal(kindLabel("licence"), "Licence");
  assert.equal(familyLabel(licence(), source), "Parāda atgūšanas pakalpojumi");
  assert.equal(familyLabel(licence()), "debt_recovery");
  assert.equal(
    sourceCaption(source),
    "avots atjaunināts 09.10.2026., kopija iegūta 09.10.2026.",
  );
  assert.equal(
    sourceCaption({ ...source, source_modified_at: null }),
    "kopija iegūta 09.10.2026.",
  );
});
