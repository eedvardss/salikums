import { test } from "node:test";
import assert from "node:assert/strict";
import {
  compass,
  isMeteoLayer,
  isStale,
  localTime,
  meteoInspection,
} from "../lib/map-meteo.ts";
import { stopDetail } from "../lib/map-mobility.ts";

test("meteo popup facts use Latvian labels, a wind compass and Riga time", () => {
  const item = meteoInspection({
    id: "meteo:RIVE99PA",
    title: "Ventspils",
    stationType: "meteo",
    temperature: 7.9,
    precipitation: 0.3,
    wind: 15.9,
    windGust: 21.6,
    windDirection: 269,
    humidity: 91,
    observedAt: "2026-10-09T21:00:00Z",
  }).items[0];
  const facts = Object.fromEntries(item.facts.map((f) => [f.label, f.value]));
  assert.match(facts["Temperatūra"], /^7,9\s°C$/);
  assert.match(facts["Vējš"], /^15,9 m\/s · R · brāzmas 21,6$/);
  // 21:00 UTC is already 00:00 on the next day in Latvia (EEST).
  assert.equal(facts["Novērojumi līdz"], "10.10. 00:00");
  assert.deepEqual(item.detail, { type: "meteo", stationId: "meteo:RIVE99PA" });
  assert.equal(isMeteoLayer("meteo"), true);
  assert.equal(isMeteoLayer("__proto__"), false);
});

test("air-quality stations keep their own source date and zone note", () => {
  const item = meteoInspection({
    id: "air:0",
    title: "Rīga-Kronvalda bulvāris",
    stationType: "air",
    pm25: 12,
    no2: 13.6,
    observedAt: "2026-09-30T00:00:00",
  }).items[0];
  const labels = item.facts.map((f) => f.label);
  assert.deepEqual(labels, ["PM2,5", "NO₂", "Jaunākais publicētais mērījums"]);
  assert.match(item.facts[2].value, /^30\.09\. 00:00 \(laiks kā avotā\)$/);
});

test("compass points, local time and staleness", () => {
  assert.deepEqual([0, 90, 180, 270, 359, -45].map(compass), [
    "Z",
    "A",
    "D",
    "R",
    "Z",
    "ZR",
  ]);
  assert.equal(localTime("2026-01-15T10:00:00Z"), "15.01. 12:00");
  const now = Date.parse("2026-10-09T22:00:00Z");
  assert.equal(isStale("2026-10-09T21:00:00Z", now), false);
  assert.equal(isStale("2026-10-09T10:00:00Z", now), true);
});

test("only stops of the timetable feeds load departures", () => {
  assert.deepEqual(
    stopDetail({
      id: "stop:0079",
      kind: "publicTransport",
      featureType: "stop",
    }),
    { type: "departures", feed: "publicTransport", stopId: "0079" },
  );
  assert.deepEqual(
    stopDetail({ id: "stop:1", kind: "trains", featureType: "stop" }),
    { type: "departures", feed: "trains", stopId: "1" },
  );
  assert.equal(
    stopDetail({
      id: "route:5",
      kind: "publicTransport",
      featureType: "route",
    }),
    undefined,
  );
  assert.equal(
    stopDetail({ id: "stop:9", kind: "cycling", featureType: "stop" }),
    undefined,
  );
});
