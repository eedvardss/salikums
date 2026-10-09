import assert from "node:assert/strict";
import test from "node:test";

const {
  HISTORIC_MAPS,
  archiveMaxZoom,
  coversPoint,
  getHistoricMap,
  groupByPeriod,
  isLocalMap,
  mapYear,
  mapsAt,
  scaleDenominator,
  scaleLabel,
} = await import("../lib/map-history-catalog.ts");
const { archiveTiles, placeBounds, tileBounds } =
  await import("../lib/map-history-warm.ts");

test("catalogue dates sort by their first year, decades included", () => {
  assert.equal(mapYear("1864"), 1864);
  assert.equal(mapYear("[1880-1883]"), 1880);
  assert.equal(mapYear("[187-]"), 1870);
  assert.equal(mapYear("[190-?]"), 1900);
  assert.equal(mapYear("[ap 1720]"), 1720);
  assert.equal(mapYear("[starp 1919 un 1921]"), 1919);
  assert.equal(mapYear("bez datuma"), null);
  const years = HISTORIC_MAPS.map((m) => mapYear(m.date) ?? 0);
  assert.deepEqual(
    years,
    [...years].sort((a, b) => a - b),
  );
});

test("scale statements are read and labelled without inventing a scale", () => {
  assert.equal(scaleDenominator("[aptuveni 1:13,200]"), 13200);
  assert.equal(scaleDenominator("Mērogs aptuveni 1:593 000"), 593000);
  assert.equal(scaleDenominator("1:50.000"), 50000);
  assert.equal(scaleDenominator(null), null);
  assert.equal(scaleLabel("[aptuveni 1:13,200]"), "ap. 1:13 200");
  assert.equal(scaleLabel("1:10,000"), "1:10 000");
  assert.equal(scaleLabel(null), null);
  assert.equal(scaleLabel("Mērogs nav norādīts"), null);
});

test("max zoom follows the measured scan, then the stated scale", () => {
  // 0.25 m per scan pixel (a town plan) is sharper than the 17 cap.
  assert.equal(archiveMaxZoom(null, 57, 0.25), 17);
  // A ~38 m/px country map stays at a country zoom.
  assert.equal(archiveMaxZoom(null, 57, 38.2), 10);
  // Measured resolution wins over the scale statement.
  assert.equal(archiveMaxZoom("1:10,000", 57, 1.1), 15);
  assert.equal(archiveMaxZoom("1:10,000", 57), 16);
  // Country-scale maps never get town-plan zooms.
  for (const id of ["91941", "656190", "50940", "50946"])
    assert.ok(getHistoricMap(id).maxZoom <= 14, id);
  assert.ok(getHistoricMap("34356").maxZoom >= 16);
});

test("footprints exclude the gaps between map sheets", () => {
  const square = (x, y, size) => [
    [x, y],
    [x + size, y],
    [x + size, y + size],
    [x, y + size],
    [x, y],
  ];
  const sheets = {
    id: "test",
    type: "archive",
    bounds: [0, 0, 10, 10],
    footprint: [square(0, 0, 4), square(6, 6, 4), square(7, 7, 1)],
  };
  assert.ok(coversPoint(sheets, [2, 2]));
  assert.equal(coversPoint(sheets, [5, 5]), false);
  assert.ok(coversPoint(sheets, [6.5, 6.5]));
  assert.equal(coversPoint(sheets, [7.5, 7.5]), false, "hole");
  assert.ok(coversPoint({ ...sheets, footprint: null }, [5, 5]));
});

test("only maps covering the view are offered, plus the current choices", () => {
  const liepaja = [21.012, 56.511];
  const here = mapsAt(liepaja, ["34356"]);
  assert.ok(
    here.some((m) => m.id === "34356"),
    "selected Riga map stays",
  );
  assert.ok(
    here.some((m) => m.id === "49633"),
    "Liepāja plan 1935",
  );
  assert.ok(
    here.some((m) => m.id === "91941"),
    "country map 1935",
  );
  assert.equal(
    here.some((m) => m.id === "49312"),
    false,
    "Riga plan does not cover Liepāja",
  );
  assert.ok(here.length < HISTORIC_MAPS.length / 2);
});

test("maps group into ordered historical periods", () => {
  const groups = groupByPeriod(
    [
      { id: "a", date: "1987" },
      { id: "b", date: "[ap 1720]" },
      { id: "c", date: "[192-]" },
      { id: "d", date: "1918" },
      { id: "e", date: "?" },
      { id: "f", date: "1900" },
    ].map((m) => ({ ...m, type: "archive" })),
  );
  assert.deepEqual(
    groups.map((g) => [g.label, g.maps.map((m) => m.id)]),
    [
      ["Līdz 1800", ["b"]],
      ["1900–1917", ["f"]],
      ["1918–1939", ["c", "d"]],
      ["1940–1990", ["a"]],
      ["Bez datējuma", ["e"]],
    ],
  );
  const all = groupByPeriod(HISTORIC_MAPS);
  assert.equal(
    all.reduce((n, g) => n + g.maps.length, 0),
    HISTORIC_MAPS.length,
  );
});

test("town maps are local; regional and country maps are not", () => {
  assert.ok(isLocalMap(getHistoricMap("34356")));
  assert.ok(isLocalMap(getHistoricMap("49645")), "Ape 1984");
  assert.equal(isLocalMap(getHistoricMap("91941")), false);
  assert.equal(isLocalMap(getHistoricMap("photo")), false);
  // Warming by place uses only town-scale maps (not the Gulf of Riga chart).
  assert.equal(isLocalMap(getHistoricMap("927317")), false);
  const riga = placeBounds("Rīga");
  assert.ok(riga[0] > 23 && riga[2] < 24.7 && riga[1] > 56.7 && riga[3] < 57.3);
});

test("warming follows each map's zoom and skips tiles between sheets", () => {
  const series = getHistoricMap("50946");
  assert.ok(series.footprint);
  const tiles = [...archiveTiles(series, null, 9)];
  const box = [...archiveTiles({ ...series, footprint: null }, null, 9)];
  assert.ok(tiles.length < box.length, `${tiles.length} < ${box.length}`);
  const town = getHistoricMap("34420");
  const zooms = new Set(
    [...archiveTiles(town, null)].map((t) => +t.path.split("/")[2]),
  );
  assert.equal(Math.max(...zooms), town.maxZoom);
  const [w, s, e, n] = tileBounds(10, 580, 313);
  assert.ok(w < 24.1 && e > 24.1 && s < 56.95 && n > 56.95);
});
