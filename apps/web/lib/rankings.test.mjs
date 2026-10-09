import assert from "node:assert/strict";
import test from "node:test";
import {
  coverageDetails,
  coverageSummary,
  defaultFilters,
  metricValue,
  municipalityLabel,
  parseRankingQuery,
  rankDescription,
  rankLabel,
  rankingQuery,
  shareLabel,
  tieNote,
} from "./rankings.ts";

const space = (text) => text.replace(/\s/g, " ");

function result(overrides = {}) {
  return {
    metric: { key: "turnover", label: "Apgrozījums", unit: "EUR", share: true },
    year: 2024,
    status: "active",
    limit: 3,
    industry: null,
    municipality: null,
    items: [
      { registration_number: "1", value: 30, rank: 1, tied: false, share: 0.5 },
      { registration_number: "2", value: 20, rank: 2, tied: true, share: 0.2 },
      { registration_number: "3", value: 20, rank: 2, tied: true, share: 0.2 },
    ],
    tie_continues: false,
    boundary_ties: null,
    ranking_method: "standard_competition",
    coverage: {
      cohort: 3286,
      with_report: 1500,
      ranked: 1490,
      without_report: 1786,
      without_value: 10,
      without_industry: { companies: 900, with_report: 412 },
      without_municipality: { companies: 900, with_report: 1 },
    },
    cohort_total: 60,
    basis: {
      municipality_code_source: "discovery_index",
      classification_years: [2023, 2024],
    },
    snapshot_at: "2026-09-20T21:40:19+02:00",
    ...overrides,
  };
}

test("URL state round-trips with defaults omitted and junk dropped", () => {
  assert.deepEqual(parseRankingQuery(""), defaultFilters);
  const filters = parseRankingQuery(
    "status=all&municipality=039&industry=62.01&year=2024&metric=employees",
  );
  assert.deepEqual(filters, {
    metric: "employees",
    year: "2024",
    industry: "6201",
    municipality: "039",
    status: "all",
  });
  assert.equal(
    rankingQuery(filters),
    "metric=employees&year=2024&industry=6201&municipality=039&status=all",
  );
  assert.equal(rankingQuery(defaultFilters), "");
  assert.deepEqual(
    parseRankingQuery(
      "metric=sales&year=24&industry=12345&municipality=39&status=inactive&offset=5",
    ),
    defaultFilters,
  );
});

test("ties are marked with = and described in words", () => {
  assert.equal(rankLabel({ rank: 2, tied: true }), "=2");
  assert.equal(rankLabel({ rank: 4, tied: false }), "4");
  assert.equal(rankDescription({ rank: 2, tied: true }), "Dalīta 2. vieta");
  assert.equal(rankDescription({ rank: 1, tied: false }), "1. vieta");
});

test("values keep units; zero is a value and unknown stays a dash", () => {
  assert.equal(space(metricValue(1125625901, "EUR")), "1 125 625 901 EUR");
  assert.equal(metricValue(0, "persons"), "0");
  assert.equal(space(metricValue(1234.5, "persons")), "1234,5");
  assert.equal(metricValue(null, "EUR"), "—");
});

test("shares never round a positive value down to zero", () => {
  assert.equal(space(shareLabel(0.1234)), "12,3 %");
  assert.equal(space(shareLabel(0.0004)), "< 0,1 %");
  assert.equal(space(shareLabel(0)), "0 %");
  assert.equal(shareLabel(null), "");
});

test("municipality labels fall back to the code, never a guessed name", () => {
  assert.equal(municipalityLabel(null), "Visa Latvija");
  assert.equal(
    municipalityLabel({ code: "040", name: "Ogres novads" }),
    "Ogres novads",
  );
  assert.equal(municipalityLabel({ code: "010", name: null }), "ATVK 010…");
});

test("coverage says how many are listed out of how many comparable", () => {
  assert.equal(
    space(coverageSummary(result())),
    "Rādīti 3 no 1490 uzņēmumiem ar 2024. gada individuālo pārskatu (EUR).",
  );
  const all = result({ coverage: { ...result().coverage, ranked: 3 } });
  assert.match(coverageSummary(all), /^Rādīti visi 3 uzņēmumi/);
  const one = result({
    items: result().items.slice(0, 1),
    coverage: { ...result().coverage, ranked: 1 },
  });
  assert.match(coverageSummary(one), /^Rādīts vienīgais uzņēmums/);
  const none = result({
    items: [],
    coverage: { ...result().coverage, ranked: 0 },
  });
  assert.match(coverageSummary(none), /nav neviena uzņēmuma/);
});

test("coverage details name missing reports, values and classifications", () => {
  const lines = coverageDetails(result()).map(space);
  assert.equal(
    lines[0],
    "Kohortā ir 3286 aktīvi uzņēmumi; 1786 no tiem nav salīdzināma 2024. gada pārskata.",
  );
  assert.match(lines[1], /^10 pārskatos šis rādītājs nav norādīts/);
  assert.match(
    lines[2],
    /^412 uzņēmumiem .* nav VID NACE koda; sarakstā tie ir/,
  );
  assert.match(lines[3], /^1 uzņēmumam .* nav VID ATVK koda; pašvaldību/);
  const filtered = coverageDetails(
    result({
      status: "all",
      industry: { code: "62", name: null },
      municipality: { code: "039", name: "Mārupes novads" },
    }),
  ).map(space);
  assert.match(filtered[0], /^Kohortā ir 3286 uzņēmumi;/);
  assert.match(filtered[2], /nav iekļauti nevienā nozarē/);
  assert.match(filtered[3], /nav iekļauti nevienā pašvaldībā/);
  const complete = coverageDetails(
    result({
      coverage: {
        ...result().coverage,
        without_value: 0,
        without_industry: { companies: 0, with_report: 0 },
        without_municipality: { companies: 0, with_report: 0 },
      },
    }),
  );
  assert.equal(complete.length, 1);
});

test("empty and fully covered cohorts are worded without zero counts", () => {
  const empty = coverageDetails(
    result({
      items: [],
      coverage: {
        ...result().coverage,
        cohort: 0,
        without_report: 0,
        ranked: 0,
      },
    }),
  );
  assert.equal(empty[0], "Kohortā nav neviena aktīva uzņēmuma.");
  const covered = coverageDetails(
    result({
      status: "all",
      coverage: { ...result().coverage, cohort: 21, without_report: 0 },
    }),
  );
  assert.equal(
    covered[0],
    "Kohortā ir 21 uzņēmums; visiem ir salīdzināms 2024. gada pārskats.",
  );
});

test("a tie continuing past the list says how many more share the value", () => {
  assert.equal(tieNote(result()), "");
  const note = space(
    tieNote(result({ tie_continues: true, boundary_ties: 5 })),
  );
  assert.match(
    note,
    /^Vērtība 20 EUR \(dalīta 2\. vieta\) ir vēl 3 uzņēmumiem/,
  );
  assert.match(note, /pēc reģistrācijas numura/);
  const single = space(
    tieNote(result({ tie_continues: true, boundary_ties: 3 })),
  );
  assert.match(single, /ir vēl 1 uzņēmumam,/);
});
