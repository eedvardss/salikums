import cityCoverage from "./map-history-city-coverage.json" with { type: "json" };
import {
  fromLks,
  historyTileAt,
  historyTilePosition,
  historyTileSpan,
  toLks,
} from "./map-history.ts";
import { number } from "./format.ts";
import archives from "./map-history-archives.json" with { type: "json" };
/** Bump with any change to how archive tiles are rendered or encoded; it keys
 * both the stored tiles and the client URL (`?v=`), so browsers refetch. */
export const ARCHIVE_TILE_VERSION = 4;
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
  /** Archive maps: LNB title in the original language. */
  title?: string;
  /** Archive maps: LNB's scale statement, verbatim; null when not stated. */
  scale?: string | null;
  /** Archive maps: last zoom with its own tiles; MapLibre overzooms beyond. */
  maxZoom?: number;
  /** Archive maps whose sheets leave gaps: footprint rings (even-odd rule). */
  footprint?: number[][][] | null;
};
const latvia: MapBounds = [20.7, 55.65, 28.3, 58.1];

const ARCHIVE_MIN_ZOOM = 5;
const ARCHIVE_MAX_ZOOM = 17;
// A 300 dpi scan resolves ~0.085 mm on paper per pixel.
const SCAN_METRES_PER_MAP_MM = 0.085 / 1000;

/** Denominator of a catalogue scale statement ("[aptuveni 1:13,200]" → 13200). */
export function scaleDenominator(scale: string | null | undefined) {
  const value = Number(
    scale?.match(/1\s*:\s*(\d[\d,.\s]*)/)?.[1]?.replace(/[,.\s]/g, ""),
  );
  return Number.isFinite(value) && value > 0 ? value : null;
}

// The measured resolution counts paper margins as map, so it slightly flatters
// the scan: accept tiles within 2^-0.25 (84 %) of it rather than a whole extra zoom.
const MEASURED_ZOOM_SLACK = 0.25;

/**
 * Zoom at which a 512px tile is as sharp as the scan, within the layer limits.
 * The measured scan resolution (metres per pixel) wins; otherwise the stated
 * scale at 300 dpi; otherwise 15.
 */
export function archiveMaxZoom(
  scale: string | null | undefined,
  latitude: number,
  metresPerPixel?: number | null,
) {
  const equator = (40075016.686 * Math.cos((latitude * Math.PI) / 180)) / 512;
  const denominator = scaleDenominator(scale);
  const zoom =
    metresPerPixel && metresPerPixel > 0
      ? Math.ceil(Math.log2(equator / metresPerPixel) - MEASURED_ZOOM_SLACK)
      : denominator
        ? Math.ceil(Math.log2(equator / (denominator * SCAN_METRES_PER_MAP_MM)))
        : 15;
  return Math.max(ARCHIVE_MIN_ZOOM, Math.min(ARCHIVE_MAX_ZOOM, zoom));
}

/** Sortable year of a catalogue date: "[187-]" → 1870, "[ap 1720]" → 1720. */
export function mapYear(date: string) {
  const match = date.match(/(\d{4})|(\d{3})-/);
  if (!match) return null;
  return match[1] ? Number(match[1]) : Number(match[2]) * 10;
}

/** "ap. 1:13 200" for an approximate statement, "1:10 000" otherwise. */
export function scaleLabel(scale: string | null | undefined) {
  const denominator = scaleDenominator(scale);
  if (!denominator) return null;
  const approximate = /aptuven|apmēram|\bap\.|\?/i.test(scale ?? "");
  return `${approximate ? "ap. " : ""}1:${number(denominator)}`;
}

/** Ground area of a lon/lat box, km². */
export function boundsArea([west, south, east, north]: MapBounds) {
  const latitude = ((south + north) / 2) * (Math.PI / 180);
  return (east - west) * 111.32 * Math.cos(latitude) * (north - south) * 110.57;
}

// Town plans and their surroundings, as opposed to regional and country maps.
const LOCAL_AREA_KM2 = 2500;
/** An archive map of a town or its surroundings (not a regional or country map). */
export const isLocalMap = (map: HistoricMap) =>
  map.type === "archive" && boundsArea(map.bounds) <= LOCAL_AREA_KM2;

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
      title: a.title,
      scale: a.scale,
      maxZoom: archiveMaxZoom(
        a.scale,
        (a.bounds[1] + a.bounds[3]) / 2,
        a.scanMetresPerPixel,
      ),
      footprint: a.footprint,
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
).sort((a, b) => (mapYear(a.date) ?? 0) - (mapYear(b.date) ?? 0));
/** Latest LNB record and WMS check (ISO date), from the catalogue builder. */
export const ARCHIVES_VERIFIED_AT =
  archives
    .map((a) => a.verifiedAt)
    .sort()
    .at(-1) ?? null;
export function getHistoricMap(id: string) {
  return HISTORIC_MAPS.find((m) => m.id === id);
}
const citySpan = historyTileSpan(cityCoverage.level);
const cityCells = new Set(cityCoverage.cells.map(([x, y]) => `${x}:${y}`));
const coversCity = (point: [number, number]) =>
  cityCells.has(historyTileAt(...toLks(...point), citySpan).join(":"));
const cityCellCenter = ([column, row]: number[]) =>
  historyTilePosition(column + 0.5, row + 0.5, citySpan);
export function cityCoverageTarget(point: [number, number]): [number, number] {
  if (coversCity(point)) return point;
  const [x, y] = toLks(...point);
  let nearest = cityCoverage.cells[0],
    distance = Infinity;
  for (const cell of cityCoverage.cells) {
    const [cx, cy] = cityCellCenter(cell);
    const dx = cx - x;
    const dy = cy - y;
    if (dx * dx + dy * dy < distance) {
      nearest = cell;
      distance = dx * dx + dy * dy;
    }
  }
  return fromLks(...cityCellCenter(nearest));
}
/** Even-odd point-in-polygon over all rings (sheets and the gaps between them). */
function insideRings(rings: number[][][], [x, y]: [number, number]) {
  let inside = false;
  for (const ring of rings)
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i],
        [xj, yj] = ring[j];
      if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi)
        inside = !inside;
    }
  return inside;
}
export function coversPoint(map: HistoricMap, point: [number, number]) {
  if (map.id === "cities") return coversCity(point);
  return (
    point[0] >= map.bounds[0] &&
    point[0] <= map.bounds[2] &&
    point[1] >= map.bounds[1] &&
    point[1] <= map.bounds[3] &&
    (!map.footprint || insideRings(map.footprint, point))
  );
}

export const HISTORY_PERIODS = [
  { id: "early", label: "Līdz 1800", until: 1799 },
  { id: "c19", label: "1800–1899", until: 1899 },
  { id: "empire", label: "1900–1917", until: 1917 },
  { id: "republic", label: "1918–1939", until: 1939 },
  { id: "soviet", label: "1940–1990", until: 1990 },
  { id: "recent", label: "Kopš 1991", until: Infinity },
] as const;

export type MapPeriod = { id: string; label: string; maps: HistoricMap[] };

/** Maps grouped into historical periods, oldest first; undated maps last. */
export function groupByPeriod(maps: HistoricMap[]): MapPeriod[] {
  const groups: MapPeriod[] = HISTORY_PERIODS.map((p) => ({
    id: p.id,
    label: p.label,
    maps: [],
  }));
  const undated: MapPeriod = { id: "undated", label: "Bez datējuma", maps: [] };
  for (const map of maps) {
    const year = mapYear(map.date);
    const index =
      year == null ? -1 : HISTORY_PERIODS.findIndex((p) => year <= p.until);
    (index < 0 ? undated : groups[index]).maps.push(map);
  }
  return [...groups, undated].filter((group) => group.maps.length);
}

/** Maps to offer at a point: those covering it, plus any already selected. */
export function mapsAt(point: [number, number], selected: string[] = []) {
  return HISTORIC_MAPS.filter(
    (m) => selected.includes(m.id) || coversPoint(m, point),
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
