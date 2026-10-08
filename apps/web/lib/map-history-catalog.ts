import cityCoverage from "./map-history-city-coverage.json" with { type: "json" };
import { toLks, fromLks, HISTORY_RESOLUTIONS } from "./map-history.ts";
import archives from "./map-history-archives.json" with { type: "json" };
export type MapBounds = [number, number, number, number];
export type HistoricMap = {
  id: string;
  date: string;
  name: string;
  place: string;
  kind: "Karte" | "Ortofoto";
  provider: "LNB" | "LĢIA";
  source: string;
  rights: string;
  access?: string;
  coverage: string;
  bounds: MapBounds;
  type: "archive" | "native" | "photo";
  maxLevel?: number;
  service?: string;
};
const latvia: MapBounds = [20.7, 55.65, 28.3, 58.1];
export const HISTORIC_MAPS: HistoricMap[] = (
  [
    ...archives.map((a) => ({
      id: a.id,
      date: a.date,
      name: a.name,
      place: a.place,
      kind: "Karte" as const,
      provider: "LNB" as const,
      source: a.source,
      rights: a.copyright,
      access: a.access,
      coverage: `${a.place} · ģeoreferencēta vēsturiskā karte. Malās iespējami tukši laukumi; senās kartes piesaiste ir aptuvena.`,
      bounds: a.bounds as MapBounds,
      type: "archive" as const,
    })),
    {
      id: "first",
      date: "1994–1999",
      name: "Latvijas melnbaltais ortofoto",
      place: "Latvija",
      kind: "Ortofoto",
      provider: "LĢIA",
      source:
        "https://www.lgia.gov.lv/lv/melnbalta-ortofotokarte-1994-1999-g-1-cikls-0",
      rights: "CC BY 4.0",
      coverage: "Latvija · 1 m. Austrumu pierobežā: 2000–2001.",
      bounds: latvia,
      type: "native",
      maxLevel: 9,
      service: "Ortofoto1_bw",
    },
    {
      id: "cities",
      date: "1997–2002",
      name: "33 pilsētu detalizētais ortofoto",
      place: "Pilsētas",
      kind: "Ortofoto",
      provider: "LĢIA",
      source:
        "https://www.lgia.gov.lv/lv/latvijas-pilsetu-ortofotokartes-1997-2002-g-0",
      rights: "CC BY 4.0",
      coverage:
        "Atsevišķas 33 pilsētas · 10–20 cm. Rīga 1999; Liepāja un Daugavpils 1997; Cēsis 1998; Jelgava un Ventspils 2001; Jūrmala 2002. Ārpus pilsētu fragmentiem attēla nav.",
      bounds: latvia,
      type: "native",
      // The service advertises finer levels that return 404 in covered cities.
      maxLevel: 9,
      service: "Latvijas_pilsetu_ortofotokartes",
    },
    {
      id: "second",
      date: "2003–2005",
      name: "Latvijas krāsainais ortofoto",
      place: "Latvija",
      kind: "Ortofoto",
      provider: "LĢIA",
      source:
        "https://www.lgia.gov.lv/lv/krasaina-ortofotokarte-2003-2005-g-2-cikls-0",
      rights: "CC BY 4.0",
      coverage: "Latvija · 1 m. Austrumu pierobežā: 2004–2006.",
      bounds: latvia,
      type: "native",
      maxLevel: 9,
      service: "Ortofoto2_rgb",
    },
    {
      id: "third",
      date: "2007–2008",
      name: "Latvijas krāsainais ortofoto",
      place: "Latvija",
      kind: "Ortofoto",
      provider: "LĢIA",
      source:
        "https://www.lgia.gov.lv/lv/krasaina-ortofotokarte-2007-2008-g-3-cikls-0",
      rights: "CC BY 4.0",
      coverage: "Latvija · 0,5 m. Uzņemšanas gads atšķiras pa teritorijām.",
      bounds: latvia,
      type: "native",
      // Level 10 is advertised but returns 404 in covered areas (checked
      // against levels 8/9 at 24.118, 56.972). Overscale the available imagery.
      maxLevel: 9,
      service: "Ortofoto3_rgb",
    },
    {
      id: "photo",
      date: "2016–2018",
      name: "Latvijas krāsainais ortofoto",
      place: "Latvija",
      kind: "Ortofoto",
      provider: "LĢIA",
      source: "https://versatiles.org/sources/",
      rights: "CC BY 4.0",
      coverage:
        "Latvija · LĢIA 6. cikls, piegāde VersaTiles. Šis ir arhīvs, nevis šodienas attēls.",
      bounds: latvia,
      type: "photo",
    },
  ] satisfies HistoricMap[]
).sort(
  (a, b) =>
    (Number(a.date.match(/\d{4}/)?.[0]) || 0) -
    (Number(b.date.match(/\d{4}/)?.[0]) || 0),
);
export function getHistoricMap(id: string) {
  return HISTORIC_MAPS.find((m) => m.id === id);
}
const citySpan = HISTORY_RESOLUTIONS[cityCoverage.level] * 512;
const cityCells = new Set(cityCoverage.cells.map(([x, y]) => `${x}:${y}`));
export function cityCoverageTarget(point: [number, number]): [number, number] {
  const [x, y] = toLks(...point);
  const column = Math.floor((x + 5120900) / citySpan);
  const row = Math.floor((3998100 - y) / citySpan);
  if (cityCells.has(`${column}:${row}`)) return point;
  let nearest = cityCoverage.cells[0],
    distance = Infinity;
  for (const cell of cityCoverage.cells) {
    const dx = (cell[0] + 0.5) * citySpan - 5120900 - x;
    const dy = 3998100 - (cell[1] + 0.5) * citySpan - y;
    if (dx * dx + dy * dy < distance) {
      nearest = cell;
      distance = dx * dx + dy * dy;
    }
  }
  return fromLks(
    (nearest[0] + 0.5) * citySpan - 5120900,
    3998100 - (nearest[1] + 0.5) * citySpan,
  );
}
export function coversPoint(map: HistoricMap, point: [number, number]) {
  if (map.id === "cities") {
    const [x, y] = toLks(...point);
    return cityCells.has(
      `${Math.floor((x + 5120900) / citySpan)}:${Math.floor((3998100 - y) / citySpan)}`,
    );
  }
  return (
    point[0] >= map.bounds[0] &&
    point[0] <= map.bounds[2] &&
    point[1] >= map.bounds[1] &&
    point[1] <= map.bounds[3]
  );
}
export function mercatorTileBounds(z: number, x: number, y: number): MapBounds {
  const half = 20037508.342789244,
    span = (half * 2) / 2 ** z;
  return [
    -half + x * span,
    half - (y + 1) * span,
    -half + (x + 1) * span,
    half - y * span,
  ];
}
