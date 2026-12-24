import { test } from "node:test";
import assert from "node:assert/strict";
import {
  activityLines,
  barHeights,
  co2Bars,
  isCurrent,
  kilograms,
  matchLabel,
  permitFacts,
  permitNote,
  statusText,
  statusTone,
  tonnes,
  verifiedBars,
} from "../lib/environment.ts";

const permit = (values = {}) => ({
  id: "vvd:ab:RI1",
  source: "vvd:ab",
  family: "ab",
  kind: "permit",
  record_number: "RI1",
  category: "B atļauja",
  status: "active",
  status_label: "Izsniegta",
  issued_on: "2016-07-22",
  valid_from: null,
  valid_until: null,
  term_label: "beztermiņa",
  suspended_on: null,
  cancelled_on: null,
  operator_name: "SIA A",
  installation_name: null,
  site_address: null,
  activity: null,
  issuer: null,
  register_url: null,
  latitude: null,
  longitude: null,
  details: [],
  items: [],
  ...values,
});
const today = new Date("2026-10-10T12:00:00Z");

test("a permit is current only while its status and dates say so", () => {
  assert.equal(isCurrent(permit(), today), true);
  assert.equal(statusTone(permit(), today), "current");
  const expired = permit({ valid_until: "2026-01-01" });
  assert.equal(isCurrent(expired, today), false);
  assert.equal(statusText(expired, today), "Izsniegta, termiņš beidzies");
  assert.equal(statusTone(expired, today), "ended");
  assert.equal(statusText(permit(), today), "Izsniegta");
  const partial = permit({
    status: "partly_suspended",
    status_label: "Apturēta daļā",
  });
  assert.equal(statusTone(partial, today), "paused");
  assert.equal(isCurrent(permit({ status: "cancelled" }), today), false);
  assert.equal(isCurrent(permit({ cancelled_on: "2026-10-01" }), today), false);
});

test("dates keep the source wording and an indefinite term is stated", () => {
  const facts = permitFacts(permit(), {
    labels: {
      issued_on: "Izsniegšanas datums",
      valid_until: "Derīguma termiņš",
    },
  });
  assert.deepEqual(facts, [
    ["Izsniegšanas datums", "22.07.2016."],
    ["Derīguma termiņš", "beztermiņa"],
  ]);
});

test("child activities are listed with code and category", () => {
  const item = {
    kind: "activity",
    code: "8.5.",
    label: "ostu piestātnes",
    category: "B kategorija",
    details: [],
  };
  assert.deepEqual(activityLines(permit({ items: [item] })), [
    "8.5. (B kategorija) ostu piestātnes",
  ]);
  assert.deepEqual(
    activityLines(permit({ activity: "Pazemes ūdens ieguve" })),
    ["Pazemes ūdens ieguve"],
  );
});

const installation = (series) => ({
  emissions: { series, releases: [], transfers: [] },
});
const point = (year, medium, metric, value, substance = "") => ({
  year,
  medium,
  metric,
  substance,
  qualifier: "",
  value,
  unit: "",
});

test("EU ETS bars use verified emissions only, in year order", () => {
  const item = installation([
    point(2024, "ets", "verified_emissions", 200),
    point(2023, "ets", "verified_emissions", 100),
    point(2024, "ets", "free_allocation", 50),
  ]);
  assert.deepEqual(verifiedBars(item), [
    { year: 2023, value: 100 },
    { year: 2024, value: 200 },
  ]);
});

test("E-PRTR CO2 kilograms become tonnes using the series reported most often", () => {
  const item = installation([
    point(2022, "air", "release", 2_000_000, "Carbon dioxide (CO2)"),
    point(2023, "air", "release", 3_000_000, "Carbon dioxide (CO2)"),
    point(
      2023,
      "air",
      "release",
      1_000_000,
      "Carbon dioxide (CO2) excluding biomass",
    ),
  ]);
  assert.deepEqual(co2Bars(item), [
    { year: 2022, value: 2000 },
    { year: 2023, value: 3000 },
  ]);
});

test("bar heights are relative to the maximum and never invisible unless zero", () => {
  assert.deepEqual(
    barHeights([
      { year: 1, value: 200 },
      { year: 2, value: 1 },
      { year: 3, value: 0 },
    ]).map((b) => b.height),
    [100, 2, 2],
  );
  assert.deepEqual(
    barHeights([{ year: 1, value: 0 }]).map((b) => b.height),
    [0],
  );
});

test("quantities use compact Latvian units", () => {
  assert.equal(tonnes(622_000), "622 tūkst. t");
  assert.equal(tonnes(1_500_000).replace(/\s/g, " "), "1,5 milj. t");
  assert.equal(tonnes(85), "85 t");
  assert.equal(kilograms(148_000), "148 t");
  assert.equal(kilograms(2.5).replace(/\s/g, " "), "2,5 kg");
});

test("match methods and revoked ETS permits are worded for people", () => {
  assert.equal(matchLabel("exact_name"), "precīzs nosaukums");
  assert.equal(matchLabel(null), "");
  assert.equal(
    permitNote({ permit_status: "REVOKED", permit_ended_on: "2016-01-12" }),
    "ES ETS atļauja atsaukta 12.01.2016.",
  );
  assert.equal(
    permitNote({ permit_status: "ACTIVE", permit_ended_on: null }),
    "",
  );
});
