import { test } from "node:test";
import assert from "node:assert/strict";
import { licenceFacts, statusDate } from "../lib/licences.ts";

const licence = (values = {}) => ({
  id: "vid:excise:1",
  family: "excise",
  kind: "licence",
  record_number: "MT 1",
  holder_name: "SIA A",
  holder_identifier: "40000000001",
  holder_country: "LV",
  holder_address: null,
  premises_address: null,
  status: "cancelled",
  status_label: "Anulēta",
  granted_on: "2009-08-25",
  valid_until: null,
  suspended_on: null,
  cancelled_on: "2012-08-10",
  restored_on: null,
  removed_on: null,
  scope: null,
  details: [],
  source: "vid:excise",
  ...values,
});

const source = {
  labels: { granted_on: "Derīga no", cancelled_on: "Anulēta" },
};

test("the status date is shown once, in the header", () => {
  const item = licence();
  assert.equal(statusDate(item), "10.08.2012.");
  assert.deepEqual(licenceFacts(item, source), [["Derīga no", "25.08.2009."]]);
});

test("an active licence keeps its other dates", () => {
  const item = licence({
    status: "active",
    cancelled_on: null,
    valid_until: "2030-01-01",
  });
  assert.equal(statusDate(item), "kopš 25.08.2009.");
  assert.deepEqual(
    licenceFacts(item, { labels: { valid_until: "Derīga līdz" } }),
    [["Derīga līdz", "01.01.2030."]],
  );
});

test("an inactive licence without a status date lists every date", () => {
  const item = licence({ status: "inactive", cancelled_on: null });
  assert.equal(statusDate(item), "");
  assert.equal(licenceFacts(item, source).length, 1);
});
