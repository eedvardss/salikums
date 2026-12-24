import assert from "node:assert/strict";
import test from "node:test";
import { toLks, fromLks, historyTileCorners } from "../lib/map-history.ts";
// Independent fixtures: PROJ via pyproj Transformer.from_crs(4326,3059,always_xy=True).
const fixtures = [
  [24.118, 56.972, 507173.6299817345, 314275.29161192104],
  [21.012, 56.524, 316206.8594128819, 268400.77871803846],
  [26.519, 55.878, 657580.2724337169, 195369.8595788842],
  [28, 58, 736352.6153023298, 435711.22905052267],
  [20.8, 55.7, 298917.90433484956, 177331.9625872532],
];
test("LKS92 forward projection agrees with independent PROJ fixtures across Latvia", () => {
  for (const [lon, lat, x, y] of fixtures) {
    const p = toLks(lon, lat);
    assert.ok(Math.abs(p[0] - x) < 0.02);
    assert.ok(Math.abs(p[1] - y) < 0.02);
  }
});
test("LKS92 inverse projection agrees with independent PROJ fixtures", () => {
  for (const [lon, lat, x, y] of fixtures) {
    const p = fromLks(x, y);
    assert.ok(Math.abs(p[0] - lon) < 0.000001);
    assert.ok(Math.abs(p[1] - lat) < 0.000001);
  }
});
test("adjacent native tile boundaries share exact geographic coordinates", () => {
  const a = historyTileCorners(8, 2722, 4153),
    right = historyTileCorners(8, 2722, 4154),
    bottom = historyTileCorners(8, 2723, 4153);
  for (let axis = 0; axis < 2; axis++) {
    assert.ok(Math.abs(a[1][axis] - right[0][axis]) < 1e-10);
    assert.ok(Math.abs(a[2][axis] - bottom[1][axis]) < 1e-10);
  }
  assert.ok(a[0][1] > a[3][1]);
  assert.ok(a[1][0] > a[0][0]);
});

const { HISTORIC_MAPS, getHistoricMap, coversPoint, mercatorTileBounds } =
  await import("../lib/map-history-catalog.ts");
test("published catalogue holds every verified public-domain LNB map and 5 orthophoto collections", () => {
  const lnb = HISTORIC_MAPS.filter((m) => m.provider === "LNB");
  assert.ok(lnb.length >= 140, `${lnb.length} LNB maps`);
  assert.equal(
    new Set(HISTORIC_MAPS.map((m) => m.id)).size,
    HISTORIC_MAPS.length,
  );
  for (const m of lnb) {
    assert.equal(m.rights, "Nav aizsargāts ar autortiesībām");
    assert.match(m.access, /^Pieejams tīmeklī/);
    assert.equal(m.bounds.length, 4);
    assert.ok(m.bounds[0] < m.bounds[2] && m.bounds[1] < m.bounds[3]);
    // Every map overlaps Latvia's box.
    assert.ok(m.bounds[0] < 28.3 && m.bounds[2] > 20.7, m.id);
    assert.ok(m.bounds[1] < 58.1 && m.bounds[3] > 55.65, m.id);
    assert.ok(m.maxZoom >= 5 && m.maxZoom <= 17, m.id);
    assert.ok(m.name && m.place && m.title, m.id);
  }
  assert.equal(HISTORIC_MAPS.filter((m) => m.kind === "Ortofoto").length, 5);
  assert.equal(getHistoricMap("75933"), undefined); // Copyright-protected Daugavpils1936 excluded.
  assert.equal(getHistoricMap("49328"), undefined); // Continent-scale extent excluded.
  assert.equal(getHistoricMap("constructor"), undefined);
});
test("curated names survive the catalogue rebuild", () => {
  assert.equal(getHistoricMap("34356").name, "Rīga pirms vaļņu nojaukšanas");
  assert.equal(getHistoricMap("91941").name, "Latvijas karte");
  assert.equal(getHistoricMap("74965").place, "Cēsis");
});
test("coverage distinguishes a Riga map from Liepaja and preserves uncertain dates", () => {
  const m = getHistoricMap("49312");
  assert.ok(coversPoint(m, [24.105, 56.955]));
  assert.equal(coversPoint(m, [21.012, 56.511]), false);
  assert.equal(getHistoricMap("437401").date, "[1925]");
});
test("Web Mercator tile boxes use north-origin XYZ and share borders", () => {
  const a = mercatorTileBounds(13, 4644, 2513),
    east = mercatorTileBounds(13, 4645, 2513),
    south = mercatorTileBounds(13, 4644, 2514);
  assert.equal(a[2], east[0]);
  assert.equal(a[1], south[3]);
  assert.ok(a[0] < a[2] && a[1] < a[3]);
});

test("city archive navigation uses real cached coverage, not all of Latvia", async () => {
  const { cityCoverageTarget } = await import("../lib/map-history-catalog.ts");
  const cities = getHistoricMap("cities");
  const elsewhere = [20.8, 57.5];
  const target = cityCoverageTarget(elsewhere);
  assert.equal(coversPoint(cities, elsewhere), false);
  assert.equal(coversPoint(cities, target), true);
  assert.deepEqual(cityCoverageTarget(target), target);
  assert.ok(cities.maxLevel <= 9);
});

// The official service returns 404 at L10/13596/20772, but valid images at
// L9/5438/8309 and L8/2719/4154 (Riga, checked 2026-10-06).
test("2007-2008 imagery overzooms its available level instead of requesting missing detail", () => {
  assert.equal(getHistoricMap("third").maxLevel, 9);
});
