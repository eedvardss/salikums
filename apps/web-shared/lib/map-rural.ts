import { gatewayInfo, assertMercatorPoint } from "./map-overlays.ts";
import type { OverlayInspection } from "./map-overlays";
import { number } from "./format.ts";

/**
 * Rural layers: melioration cadastre, LAD field blocks and declared fields (all
 * CC0 services of ĢEOLatvija / VRAA, stored tile by tile by atlas.maps.context.tiles)
 * and the Latvia-wide LĢIA terrain hillshade (atlas.maps.context.relief).
 */
const GROUP = "Lauki un reljefs";
const SERVICE = "ĢEOLatvija / VRAA";
const geolatvija = (slug: string) =>
  `https://data.gov.lv/dati/lv/dataset/${slug}`;
const contextTile = (kind: string) =>
  `/api/v1/map/context/${kind}/{z}/{x}/{y}.png?v=1`;

export const RURAL_LAYERS = {
  melioration: {
    label: "Meliorācijas kadastrs",
    group: GROUP,
    description:
      "Valsts meliorācijas kadastrā reģistrētās nosusināšanas sistēmas (zaļi laukumi), ūdensnotekas, grāvji un drenāžas caurules. Grāvji parādās tuvinot. Kadastrā informācija tiek papildināta pakāpeniski, tāpēc tukša vieta nenozīmē, ka meliorācijas nav; objektu stāvokli un piederību pārbaudi pie ekspluatētāja. Klikšķis rāda tuvākos objektus.",
    minzoom: 7,
    maxzoom: 19,
    sourceUrl: geolatvija("latvijas-meliorcijas-kadastra-karte-wms"),
    attribution: `Meliorācijas kadastrs · ${SERVICE} · CC0`,
    tileUrl: contextTile("melioration"),
    inspectable: true,
  },
  fieldBlocks: {
    label: "Lauku bloki (LAD)",
    group: GROUP,
    description:
      "LAD lauku bloku robežas — atsauces zemes vienības platību maksājumu pieteikumiem. Bloks nav īpašuma robeža un neapliecina, ka tas ir deklarēts vai apstrādāts. Avots zīmē robežas tikai tuvos mērogos; tālākā skatā rādām to pašu karti samazinātu.",
    minzoom: 11,
    maxzoom: 19,
    sourceUrl: geolatvija("lauku-bloku-eotelpisk-informcija-wms"),
    attribution: `LAD lauku bloki · ${SERVICE} · CC0`,
    tileUrl: contextTile("fieldBlocks"),
    inspectable: true,
  },
  declaredFields: {
    label: "Deklarētie lauki (LAD)",
    group: GROUP,
    description:
      "Lauksaimnieku šogad LAD pieteiktie lauki: kontūra, kultūra un pieteiktā platība. Dati nesatur lauksaimnieka vārdu vai numuru. Pieteikums nav faktiskā sējumu uzskaite, un robeža nav īpašuma robeža. Avots atjauno datus katru dienu, mūsu kopija var atpalikt līdz mēnesim. Tālākā skatā karte ir samazināta.",
    minzoom: 11,
    maxzoom: 19,
    sourceUrl: geolatvija("lauku-informcija-wms"),
    attribution: `LAD lauku informācija · ${SERVICE} · CC0`,
    tileUrl: contextTile("declaredFields"),
    inspectable: true,
  },
  reliefLatvia: {
    label: "Reljefs · visa Latvija",
    group: "Reljefs",
    description:
      "LĢIA digitālais reljefa modelis ar 20 m soli (aerolāzerskenēšana 2013.–2019. g.), pārvērsts ēnojumā ar pastiprinātu reljefu: tumšāk — ēnā, gaišāk — apgaismotās nogāzēs. Ēkas, koki un mežs nav ietverti; izšķirtspēja piemērota novadu un lauku reljefam, ne atsevišķiem pagalmiem. Klikšķis rāda zemes augstumu virs jūras (LAS-2000,5).",
    minzoom: 5,
    maxzoom: 13,
    sourceUrl: "https://www.lgia.gov.lv/lv/atvertie-dati",
    attribution:
      '<a href="https://www.lgia.gov.lv/lv/atvertie-dati" target="_blank" rel="noopener">© LĢIA</a> · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a>',
    tileUrl: "/api/v1/map/relief/{z}/{x}/{y}.png?v=1",
    inspectable: true,
  },
};
export type RuralKind = keyof typeof RURAL_LAYERS;
export const isRuralLayer = (kind: string): kind is RuralKind =>
  Object.hasOwn(RURAL_LAYERS, kind);
/** Overlays that carry their own transparency and sit under 3D buildings. */
export const HILLSHADE_KINDS = ["reliefRiga", "reliefLatvia"];
export const RELIEF_LATVIA = "reliefLatvia";

/**
 * The service prints LAD crop codes on its field outlines. The commonest ones with
 * the names the same service returns for them, so the map labels can be read.
 */
export const CROP_CODES: [string, string][] = [
  ["112", "Kvieši, ziemas"],
  ["111", "Kvieši, vasaras"],
  ["710", "Ilggadīgie zālāji"],
  ["212", "Rapsis, ziemas"],
  ["140", "Auzas, vasaras"],
  ["131", "Mieži, vasaras"],
  ["132", "Mieži, ziemas"],
  ["121", "Rudzi"],
  ["410", "Pupas"],
  ["420", "Zirņi"],
  ["160", "Griķi"],
  ["610", "Papuve"],
  ["612", "Zaļmēslojuma augu papuve"],
  ["720", "Aramzemē sētu zālaugu maisījums"],
];

/** Legend of the melioration style (colours repeat atlas.maps.context.rural_layers). */
export const MELIORATION_LEGEND: {
  label: string;
  color: string;
  area?: boolean;
}[] = [
  { label: "Nosusināšanas sistēma", color: "#2f8f6b", area: true },
  { label: "Valsts nozīmes ūdensnotekas", color: "#0b3f7a" },
  { label: "Lielie savācēji", color: "#0b3f7a" },
  { label: "Koplietošanas savācēji un grāvji", color: "#1b6fb5" },
  { label: "Drenāžas caurules", color: "#6aa6d6" },
];

const OBJECT_TYPES: Record<string, string> = {
  zmni_drain_system: "Nosusināšanas sistēma",
  zmni_drain_collectors: "Savācējs",
  zmni_big_drain_collectors: "Liels savācējs",
  zmni_ditches: "Grāvis",
  zmni_state_rivers_line: "Valsts nozīmes ūdensnotece",
  zmni_state_controlled_rivers: "Valsts kontrolēta ūdensnotece",
  zmni_drainpipes: "Drenāžas caurule",
  zmni_catchment: "Noteces baseins",
  zmni_polder_territory: "Polderis",
  zmni_dam: "Aizsprosts",
};

type Row = Record<string, unknown>;
const text = (value: unknown) => {
  if (typeof value !== "string" && typeof value !== "number") return null;
  const result = String(value).trim();
  return result && result !== "Null" ? result.slice(0, 300) : null;
};
const decimal = (value: unknown) => {
  const parsed = Number(String(value ?? "").replace(",", "."));
  return Number.isFinite(parsed) && String(value ?? "").trim() ? parsed : null;
};
const features = (data: unknown): { id?: unknown; properties: Row }[] => {
  const list =
    data && typeof data === "object" && "features" in data
      ? (data as { features: unknown }).features
      : null;
  if (!Array.isArray(list)) throw new Error("Nederīga lauku datu atbilde");
  return list.filter(
    (item): item is { id?: unknown; properties: Row } =>
      !!item && typeof item === "object" && typeof item.properties === "object",
  );
};

export function parseMelioration(data: unknown): OverlayInspection {
  const found = features(data);
  const items = found.slice(0, 6).map((feature, index) => {
    const p = feature.properties;
    const type = String(feature.id ?? "").split(".")[0];
    const facts: { label: string; value: string }[] = [];
    const add = (label: string, value: string | null) => {
      if (value) facts.push({ label, value });
    };
    add("Apraksts", text(p.description));
    add("Projekts", text(p.project));
    add("Nodots ekspluatācijā", text(p.exploitationyear));
    add("Kadastra kods", text(p.code));
    add("Kartes lapa", text(p.mapleaf));
    const area = decimal(p.shape_area);
    const length = decimal(p.shape_length);
    if (type === "zmni_drain_system" && area)
      add("Platība", `${number(area / 10000, 1)} ha`);
    else if (length) add("Garums", `${number(length)} m`);
    return {
      id: `melioration-${type}-${text(p.objectid) ?? index}`,
      title: OBJECT_TYPES[type] ?? "Meliorācijas objekts",
      facts,
    };
  });
  return { items, limited: found.length > 6 };
}

export function parseFieldBlocks(data: unknown): OverlayInspection {
  const found = features(data);
  const items = found.slice(0, 6).map((feature, index) => {
    const p = feature.properties;
    const facts: { label: string; value: string }[] = [];
    const add = (label: string, value: string | null) => {
      if (value) facts.push({ label, value });
    };
    add("Bloka numurs", text(p.BLOCK_NUMBER));
    const area = decimal(p.BLOCK_AREA);
    if (area !== null) add("Platība", `${number(area, 2)} ha`);
    add("Spēkā no", text(p.VALID_FROM)?.slice(0, 10) ?? null);
    return {
      id: `fieldBlocks-${text(p.OBJECTID) ?? index}`,
      title: "Lauku bloks",
      facts,
    };
  });
  return { items, limited: found.length > 6 };
}

export function parseDeclaredFields(data: unknown): OverlayInspection {
  const found = features(data);
  const items = found.slice(0, 6).map((feature, index) => {
    const p = feature.properties;
    const facts: { label: string; value: string }[] = [];
    const add = (label: string, value: string | null) => {
      if (value) facts.push({ label, value });
    };
    add("Kultūra", text(p.PRODUCT_DESCRIPTION));
    const area = decimal(p.AREA_DECLARED);
    if (area !== null) add("Pieteiktā platība", `${number(area, 2)} ha`);
    add("Pieteikuma gads", text(p.PERIOD_CODE));
    add("Atbalsta veidi (LAD apzīmējumi)", text(p.AID_FORMS));
    add("Dati mainīti", text(p.DATA_CHANGED_DATE)?.slice(0, 10) ?? null);
    return {
      id: `declaredFields-${text(p.OBJECTID) ?? index}`,
      title: "Deklarētais lauks",
      facts,
    };
  });
  return { items, limited: found.length > 6 };
}

const PARSERS: Record<string, (data: unknown) => OverlayInspection> = {
  melioration: parseMelioration,
  fieldBlocks: parseFieldBlocks,
  declaredFields: parseDeclaredFields,
};

export async function inspectRural(
  kind: RuralKind,
  lng: number,
  lat: number,
  signal: AbortSignal,
): Promise<OverlayInspection> {
  if (kind === RELIEF_LATVIA) return inspectReliefLatvia(lng, lat, signal);
  assertMercatorPoint(lng, lat);
  return PARSERS[kind](
    await gatewayInfo(
      kind,
      lng,
      lat,
      signal,
      "Lauku dati pašlaik nav pieejami",
    ),
  );
}

async function inspectReliefLatvia(
  lng: number,
  lat: number,
  signal: AbortSignal,
): Promise<OverlayInspection> {
  const params = new URLSearchParams({
    lng: lng.toFixed(6),
    lat: lat.toFixed(6),
  });
  const response = await fetch(`/api/v1/map/relief/elevation?${params}`, {
    signal,
  });
  if (response.status === 404) return { items: [], limited: false };
  if (!response.ok) throw new Error("Reljefa augstumu neizdevās iegūt.");
  const { elevation } = (await response.json()) as { elevation: number };
  return {
    items: [
      {
        id: `reliefLatvia-${lng.toFixed(5)}-${lat.toFixed(5)}`,
        title: "Reljefs · LĢIA DTM",
        facts: [
          {
            label: "Zemes virsmas augstums",
            value: `${number(elevation, 1)} m (LAS-2000,5)`,
          },
          { label: "Modeļa režģis", value: "20 m · uzmērīts 2013.–2019. g." },
        ],
      },
    ],
    limited: false,
  };
}
