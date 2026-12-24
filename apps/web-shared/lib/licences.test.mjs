import assert from "node:assert/strict";
import test from "node:test";
import {
  displayNumber,
  familyLabel,
  familySummary,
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
    holder_address: "Piemēru iela 1, Rīga, LV-1010",
    premises_address: "Skolparauga iela 2, Cēsis, LV-4101",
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
    ["Pakalpojumu sniegšanas adrese", "Skolparauga iela 2, Cēsis, LV-4101"],
    ["Licence spēkā no", "20.07.2016."],
    ["Licences beigu datums", "19.07.2019."],
    ["Pārlicencēšanas reģistrācijas numurs", "PA-2022-7"],
    ["Pārlicencēšanas beigu datums", "20.07.2025."],
    ["Komersanta juridiskā adrese", "Piemēru iela 1, Rīga, LV-1010"],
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
  assert.deepEqual(facts.map(([label, value]) => [label, space(value)]).at(3), [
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
    statusDate(
      licence({ status: "active", granted_on: "2026-10-11" }),
      "2026-10-10",
    ),
    "no 11.10.2026.",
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

test("a composite stored key shows its licence number and hides machine details", () => {
  const item = licence({
    record_number: "A00117/754",
    details: [
      { label: "Licences numurs", value: "A00117", type: "number" },
      { label: "Darbības vietas ID", value: "754", type: "key" },
      { label: "Darbības vieta", value: "Mēness aptieka 81", type: "text" },
    ],
  });
  assert.equal(displayNumber(item), "A00117");
  assert.equal(displayNumber(licence()), "PA-2016-017");
  const labels = licenceFacts(item, source).map(([label]) => label);
  assert.equal(labels.includes("Darbības vieta"), true);
  assert.equal(labels.includes("Darbības vietas ID"), false);
  assert.equal(labels.includes("Licences numurs"), false);
});

test("approved establishments are current; family summaries list current first", () => {
  assert.equal(statusTone("approved"), "current");
  assert.equal(
    statusDate(licence({ status: "approved", status_label: "Atzīts" })),
    "",
  );
  assert.equal(
    familySummary({
      source: "zva:pharmacy",
      total: 859,
      statuses: [
        { status: "suspended", status_label: "Apturēta", count: 12 },
        { status: "active", status_label: "Spēkā", count: 847 },
      ],
    }),
    "Spēkā 847 · Apturēta 12",
  );
});
