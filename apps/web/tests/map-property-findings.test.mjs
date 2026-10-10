import { test } from "node:test";
import assert from "node:assert/strict";
import {
  buildFindings,
  encumbranceAreaM2,
  quietLine,
} from "../lib/map-property-findings.ts";

const enc = (code, name, area = 0.01, extra = {}) => ({
  code,
  name,
  date: "2025-02-01",
  area,
  unit: "ha",
  number: "",
  ...extra,
});
const RADAR = enc(
  "7312070202",
  "navigācijas tehniskā līdzekļa aviācijas gaisa kuģu lidojumu drošības nodrošināšanai tālās ietekmes zona",
  0.1664,
);
const GAS = enc(
  "7312080101",
  "ekspluatācijas aizsargjoslas teritorija gar gāzesvadu ar spiedienu līdz 0,4 megapaskāliem",
  0.006,
);
const COMMS = enc(
  "7312040100",
  "ekspluatācijas aizsargjoslas teritorija gar pazemes elektronisko sakaru tīklu līniju un kabeļu kanalizāciju",
  0.0112,
);
const ROAD = enc("7315030100", "ceļa servitūta teritorija", 0.0198, {
  date: "",
  number: "1",
});

const part = (label, state, value = null, date = null) => ({
  label,
  state,
  value,
  date,
});
const row = (id, label, parts, extra = {}) => ({
  id,
  label,
  state: parts.some((p) => p.state === "signal") ? "signal" : "clear",
  parts,
  sources: [
    {
      name: "VZD · kadastra apgrūtinājumi",
      url: "https://data.gov.lv/x",
      licence: "CC BY 4.0",
      date: "2026-09-26",
    },
  ],
  note: null,
  ...extra,
});
const clearRisks = {
  summary: { signals: 0, clear: 4, nodata: 1 },
  rows: [
    row("heritage", "Kultūras mantojums", [
      part("Kultūras piemineklis", "clear", "nav konstatēts", "2026-09-26"),
    ]),
    row("noise", "Troksnis", [
      part("Lidosta", "clear", "Lden zem 50 dB", "2021"),
    ]),
    row("flood", "Plūdi", [part("Reizi 10 gados (10 %)", "clear")]),
    row("pollutionHistorical", "Piesārņota vieta", [
      part("Piesārņota vieta", "clear"),
    ]),
    row(
      "degradedBuildings",
      "Degradēta būve",
      [part("Degradēta būve (Rīga)", "nodata")],
      {
        state: "nodata",
      },
    ),
    row("zone", "Plānotā izmantošana", [
      part(
        "Funkcionālais zonējums",
        "info",
        "DzM · Mazstāvu dzīvojamās apbūves teritorija",
        "2026-09-03",
      ),
    ]),
  ],
};
const item = (id, title, facts, url) => ({ id, title, facts, url });
const fact = (label, value) => ({ label, value });
const check = (id, label, items, extra = {}) => ({
  id,
  group: "Plānojums",
  label,
  status: items.length ? "found" : "clear",
  summary: items.length ? label : "Šajā punktā ieraksta nav",
  items,
  severity: 1,
  source: { name: "TAPIS / VDAA", url: "https://tapis.gov.lv" },
  ...extra,
});

test("one finding per code, explained in plain words with the official name kept", () => {
  const result = buildFindings({
    encumbrances: [
      RADAR,
      GAS,
      COMMS,
      ROAD,
      enc("7312040100", COMMS.name, 0.001),
    ],
  });
  const radar = result.items.find((f) => f.codes.includes("7312070202"));
  assert.match(radar.title, /radionavigācijas/);
  assert.equal(radar.areaM2, 1664);
  assert.equal(radar.basis, "Aizsargjoslu likums, 21. un 50. pants");
  assert.equal(
    radar.official[0],
    "Navigācijas tehniskā līdzekļa aviācijas gaisa kuģu lidojumu drošības nodrošināšanai tālās ietekmes zona",
  );
  const utilities = result.items.find((f) => f.id === "group-utilities");
  assert.equal(utilities.parts.length, 2);
  assert.match(utilities.title, /\(gāze, sakari\)/);
  // the two comms records are one code, area summed
  const comms = utilities.parts.find((f) => f.codes[0] === "7312040100");
  assert.equal(Math.round(comms.areaM2), 122);
  const servitude = result.items.find((f) => f.codes.includes("7315030100"));
  assert.match(servitude.title, /Ceļa servitūts/);
  assert.equal(servitude.severity, 1);
});

test("technical valuation marks never become items", () => {
  const result = buildFindings({
    encumbrances: [
      enc(
        "8317030100",
        "Lauku zemei izvērtējamo apgrūtinājumu pārklājuma teritorija zemes kadastrālās vērtības aprēķinam",
      ),
    ],
  });
  assert.equal(result.items.length, 0);
  assert.equal(result.technical.length, 1);
});

test("heritage risk signals and the matching encumbrances are listed once", () => {
  const risks = {
    summary: { signals: 1, clear: 0, nodata: 0 },
    rows: [
      row("heritage", "Kultūras mantojums", [
        part(
          "Kultūras piemineklis",
          "signal",
          "Valsts nozīmes pilsētbūvniecības piemineklis",
          "2026-09-26",
        ),
        part(
          "UNESCO pasaules mantojums",
          "signal",
          "Iekļauts UNESCO pasaules mantojuma sarakstā",
          "2026-09-26",
        ),
        part(
          "Aizsardzības zona ap pieminekli",
          "clear",
          "nav konstatēts",
          "2026-09-26",
        ),
      ]),
    ],
  };
  const withEncumbrances = buildFindings({
    risks,
    encumbrances: [
      enc("7314010602", "valsts nozīmes pilsētbūvniecības piemineklis"),
      enc("7314010104", "valsts nozīmes arhitektūras piemineklis"),
      enc(
        "7314010700",
        "kultūras piemineklis, kas atbilstoši UNESCO Konvencijai iekļauts sarakstā",
      ),
    ],
  });
  assert.equal(
    withEncumbrances.items.filter((f) => /UNESCO/.test(f.title)).length,
    1,
  );
  const monuments = withEncumbrances.items.find(
    (f) => f.id === "group-monuments",
  );
  assert.equal(monuments.parts.length, 2);
  assert.equal(monuments.severity, 2);
  // without the cadastral packet the risk signals still appear
  const riskOnly = buildFindings({ risks });
  assert.equal(riskOnly.items.length, 2);
  assert.ok(riskOnly.items.every((f) => f.severity === 2));
  // the quiet part of a signalled row keeps its own name
  assert.deepEqual(
    riskOnly.clear.map((e) => e.label),
    ["aizsardzības zona ap pieminekli"],
  );
});

test("TAPIS restrictions merge into the cadastral record and add the planning document", () => {
  const restrictions = check(
    "restrictions",
    "Apgrūtinātās teritorijas",
    [
      item(
        "r1",
        "Navigācijas tehniskā līdzekļa aviācijas gaisa kuģu lidojumu drošības nodrošināšanai tālās ietekmes zona",
        [
          fact("Kods", "7312070202"),
          fact("Teritorija", "Ķekavas novads"),
          fact("Plānošanas dokuments", "Ķekavas novada teritorijas plānojums"),
          fact("Dokumenta ID", "28443"),
          fact("Datu izmaiņas", "10.06.2026."),
          fact("Piezīmes", "15 km"),
        ],
        "https://tapis.gov.lv/doc/28443",
      ),
    ],
    { severity: 2 },
  );
  const result = buildFindings({
    encumbrances: [RADAR],
    checks: [restrictions],
  });
  assert.equal(result.items.length, 1);
  const radar = result.items[0];
  assert.ok(
    radar.facts.some((f) => f.label === "Dokumenta ID" && f.value === "28443"),
  );
  assert.equal(radar.link.href, "https://tapis.gov.lv/doc/28443");
  assert.equal(radar.sources.length, 2);
  // TAPIS alone still produces the item
  const alone = buildFindings({ checks: [restrictions] });
  assert.equal(alone.items.length, 1);
  assert.match(alone.items[0].title, /radionavigācijas/);
});

test("special-rule territories, plans and the zone each become one plain line", () => {
  const checks = [
    check("specialConditions", "Teritorijas ar īpašiem noteikumiem", [
      item(
        "t1",
        "Teritorijas, kurās ierīkojamas centralizētas ūdensapgādes un kanalizācijas sistēmas",
        [
          fact("Apzīmējums", "TIN13"),
          fact("Kods", "1020103"),
          fact("Plānošanas dokuments", "Ķekavas novada teritorijas plānojums"),
        ],
      ),
      item("t2", "Spēkā esoša detālplānojuma teritorija", [
        fact("Kods", "1020101"),
      ]),
    ]),
    check("detailedPlans", "Detālplānojums", [
      item("d1", "Detālplānojums", [
        fact("Kods", "40605"),
        fact("Plānošanas dokuments", "Saimniecības “Lejas” detālplānojums"),
      ]),
    ]),
    check("restrictions", "Apgrūtinātās teritorijas", []),
    check("localPlans", "Lokālplānojums", []),
  ];
  const result = buildFindings({ checks, risks: clearRisks });
  const titles = result.items.map((f) => f.title);
  assert.ok(
    titles.some((t) => /centralizēta ūdensapgāde vai kanalizācija/.test(t)),
  );
  assert.ok(titles.some((t) => /detālplānojuma teritorijā/.test(t)));
  // TIN 1020101 repeats the detailed plan
  assert.equal(titles.filter((t) => /detālplānojuma/i.test(t)).length, 1);
  const zone = result.items.at(-1);
  assert.equal(zone.id, "zone");
  assert.equal(
    zone.title,
    "Teritorijas plānojumā noteikta izmantošana: mazstāvu dzīvojamā apbūve (DzM).",
  );
  assert.equal(zone.severity, 0);
  assert.equal(
    zone.official[0],
    "DzM · Mazstāvu dzīvojamās apbūves teritorija",
  );
  assert.ok(
    result.items.every(
      (f, i, all) => i === 0 || all[i - 1].severity >= f.severity,
    ),
  );
});

test("checks without findings become one quiet line that keeps no-data apart", () => {
  const result = buildFindings({
    risks: clearRisks,
    checks: [
      check("restrictions", "Apgrūtinātās teritorijas", []),
      check("riskZones", "Riska teritorijas", [], { status: "unavailable" }),
    ],
  });
  assert.equal(result.items.length, 1); // only the zone
  assert.equal(
    quietLine(result),
    "Pārbaudīts bez atzīmēm: kultūras mantojums, troksnis, plūdi, piesārņojums, plānošanas dokumentu apgrūtinājumi · nav datu: degradētas būves · neizdevās pārbaudīt: plānošanas riska teritorijas",
  );
  assert.equal(result.nodata[0].detail[0].state, "nodata");
});

test("risk signals below a restriction carry no icon severity", () => {
  const result = buildFindings({
    risks: {
      summary: { signals: 2, clear: 0, nodata: 0 },
      rows: [
        row(
          "noise",
          "Troksnis",
          [
            part(
              "Rīgas aglomerācija (visi avoti)",
              "signal",
              "Lden 60–64 dB · Lnight 50–54 dB",
              "2021",
            ),
          ],
          { note: "Signāls: Lden ≥ 55 dB vai Lnight ≥ 50 dB" },
        ),
        row("pollutionHistorical", "Piesārņota vieta", [
          part(
            "Piesārņota vai potenciāli piesārņota vieta",
            "signal",
            "Reval hotel Latvia, bijusī DUS teritorija · 80 m",
            "2024-10",
          ),
        ]),
      ],
    },
  });
  assert.equal(result.items.length, 2);
  assert.ok(result.items.every((f) => f.severity === 1));
  assert.match(result.items[0].facts.at(-1).value, /Lden ≥ 55 dB/);
});

test("cadastral marks and building flags are kept as plain items", () => {
  const result = buildFindings({
    marks: [
      {
        scope: "property",
        label: "Zemes vienība sadalīta",
        date: "01.01.2024.",
      },
    ],
    flags: { unauthorised: true },
  });
  assert.equal(result.items.length, 2);
  assert.ok(
    result.items.some((f) =>
      /Kadastra atzīme: zemes vienība sadalīta/.test(f.title),
    ),
  );
});

test("several special-rule territories become one expandable item with their own sentences", () => {
  const tin = (id, code, title) =>
    item(id, title, [fact("Apzīmējums", `TIN${id}`), fact("Kods", code)]);
  const result = buildFindings({
    checks: [
      check("specialConditions", "Teritorijas ar īpašiem noteikumiem", [
        tin(
          "12",
          "1020102",
          "Teritorijas, kurās ierīkojamas centralizētas ūdensapgādes sistēmas",
        ),
        tin(
          "13",
          "1020103",
          "Teritorijas, kurās ierīkojamas centralizētas kanalizācijas sistēmas",
        ),
      ]),
    ],
  });
  assert.equal(result.items.length, 1);
  assert.equal(result.items[0].parts.length, 2);
  assert.match(
    result.items[0].title,
    /Teritorijas ar īpašiem noteikumiem \(TIN\)/,
  );
  // the sentence follows the plan's own name for the territory, not the generic code
  assert.ok(
    result.items[0].parts.every((p) =>
      /ūdensapgāde vai kanalizācija/.test(p.title),
    ),
  );
});

test("nearby construction cases are a finding, and quiet when there are none", () => {
  const bis = { name: "BIS / BVKB", url: "https://data.gov.lv/bis" };
  const found = check(
    "demolition",
    "Nojaukšana",
    [item("c1", "Būves nojaukšana", [fact("BIS lieta", "BIS-1")])],
    { summary: "1 lieta līdz 60 m", source: bis },
  );
  const none = check("newBuildings", "Jaunbūves", [], { source: bis });
  const result = buildFindings({ checks: [found, none] });
  assert.equal(result.items.length, 1);
  assert.match(
    result.items[0].title,
    /^Nojaukšana tuvumā: 1 lieta līdz 60 m — pēc BIS/,
  );
  assert.equal(result.items[0].severity, 1);
  assert.ok(result.clear.some((e) => e.label === "jaunbūvju lietas tuvumā"));
});

test("encumbrance areas are read in m² whatever the unit", () => {
  assert.equal(encumbranceAreaM2({ area: 0.5, unit: "ha" }), 5000);
  assert.equal(encumbranceAreaM2({ area: 12, unit: "m2" }), 12);
  assert.equal(encumbranceAreaM2({ area: 12, unit: "" }), null);
  assert.equal(encumbranceAreaM2({ area: null, unit: "ha" }), null);
});
