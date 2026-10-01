import type { OverlayInspection } from "./map-overlays";

const GATEWAY = "https://geo-dpps.viss.gov.lv/api/DPPSPackage/client/";
const FLOOD = `${GATEWAY}3._cikla_L_556_karVbb/cc6f2ed3-dbfb-42d0-98e1-4d9f10f57fea`;
const RIGA = `${GATEWAY}Strategisk_543_0dUmNK/9a89d052-659f-48a8-b951-e09056379daf`;
const RAIL = `${GATEWAY}Strategisk_542_w8ag6R/15236df6-03a0-44b0-b5f7-6b54a8a8ce4d`;
const AIRPORT = `${GATEWAY}Strategisk_541_gEG8zU/c4a0baca-5980-44bc-8f33-2e01d89616ec`;

// Official per-layer WMS EX_GeographicBoundingBox, verified 2026-10-01.
// Avoid asking the Riga noise services to render unrelated regions of Latvia.
const NOISE_BOUNDS: Record<string, [number, number, number, number]> = {
  noiseRiga: [23.901978, 56.849429, 24.384704, 57.095034],
  noiseRigaNight: [23.901906, 56.849422, 24.384946, 57.095648],
  noiseRail: [24.018644, 56.803331, 24.640481, 56.962299],
  noiseAirport: [23.89329, 56.823732, 24.047757, 57.033351],
};

function wms(
  kind: string,
  endpoint: string,
  layer: string,
  label: string,
  description: string,
  catalogue: string,
) {
  return {
    endpoint,
    layer,
    label,
    description,
    group: "Riski un vide",
    inspectable: true,
    sourceUrl: `https://data.gov.lv/dati/dataset/${catalogue}`,
    attribution: "LVĢMC / ĢEO Latvija · CC0",
    tileUrl: `/api/v1/map/context/${kind}/{z}/{x}/{y}.png?v=1`,
    legendUrl: `${endpoint}?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetLegendGraphic&LAYER=${layer}&FORMAT=image/png`,
    minzoom: 4,
    maxzoom: 19,
    bounds: NOISE_BOUNDS[kind],
  };
}
function snapshot(
  kind: string,
  label: string,
  description: string,
  sourceUrl: string,
  attribution: string,
) {
  return {
    endpoint: "",
    layer: kind,
    label,
    description,
    group: "Riski un vide",
    inspectable: true,
    sourceUrl,
    attribution,
    tileUrl: `/api/v1/map/environment/${kind}/{z}/{x}/{y}.png`,
    legendUrl: undefined,
    maxzoom: 19,
    minzoom: 4,
  };
}

/** Sources and positive spatial probes are recorded in map-environment-2026-10-01.md. */
export const MAP_ENVIRONMENT = {
  floodSea: wms(
    "floodSea",
    FLOOD,
    "1",
    "Jūras plūdi · 1%",
    "Jūras vējuzplūdi, 3. cikls: 1% varbūtība gadā (100 gadu scenārijs). Tas nav visu plūdu veidu vai konkrēta gada prognozes slānis.",
    "3-cikla-latvijas-pldu-postjumu-vietu-un-pldu-riska-kartes-wms2",
  ),
  floodSpring: wms(
    "floodSpring",
    `${GATEWAY}3._cikla_L_557_7iFPTq/b7ad025f-833a-4b4f-a845-d5cec9d24092`,
    "1",
    "Pavasara plūdi · 1%",
    "Pavasara palu applūšana, 3. cikls: 1% varbūtība gadā. Modelētais scenārijs nav aktuāls brīdinājums vai drošības garantija ārpus iekrāsotajām teritorijām.",
    "3-cikla-latvijas-pldu-postjumu-vietu-un-pldu-riska-kartes-wms1",
  ),
  floodIce: wms(
    "floodIce",
    `${GATEWAY}3._cikla_L_558_jIS73E/3322e012-8cb3-4a4c-8acf-a467e25a17b3`,
    "1",
    "Ledus plūdi · 1%",
    "Ledus sastrēgumu applūšana, 3. cikls: 1% varbūtība gadā. Tiek attēlotas avotā kartētās teritorijas; tukšs slānis nenozīmē riska neesamību.",
    "3-cikla-latvijas-pldu-postjumu-vietu-un-pldu-riska-kartes-wms",
  ),
  noiseRiga: wms(
    "noiseRiga",
    RIGA,
    "9",
    "Troksnis Rīgā · Lden",
    "Rīgas aglomerācijas visu avotu modelētais diennakts trokšņa rādītājs Lden, dB. Stratēģiska karte, nevis mērījums šobrīd.",
    "stratisks-troku-kartes-wms2",
  ),
  noiseRigaNight: wms(
    "noiseRigaNight",
    RIGA,
    "8",
    "Troksnis Rīgā · nakts",
    "Rīgas aglomerācijas visu avotu modelētais nakts trokšņa rādītājs Lnight, dB. Ārpus kartētā tvēruma nav novērtējuma.",
    "stratisks-troku-kartes-wms2",
  ),
  noiseRail: wms(
    "noiseRail",
    RAIL,
    "0",
    "Dzelzceļa troksnis",
    "Galveno dzelzceļu stratēģiskais trokšņa rādītājs Lden, dB. Slānis neaptver visu dzelzceļa tīklu.",
    "stratisks-troku-kartes-wms",
  ),
  noiseAirport: wms(
    "noiseAirport",
    AIRPORT,
    "1",
    "Lidostas troksnis",
    "Lidostas stratēģiskais trokšņa rādītājs Lden, dB. Modelētais ilgtermiņa troksnis kartētajā teritorijā.",
    "stratisks-troku-kartes-wms4",
  ),
  pollutionHistorical: snapshot(
    "pollutionHistorical",
    "Piesārņotās vietas · 2024",
    "2024. gada oktobra piesārņoto (sarkans) un potenciāli piesārņoto (dzintara) vietu koordinātas. Vēsturisks reģistra izraksts; aktuālo statusu pārbaudiet VVD. Klikšķis meklē avota punktus 50 m rādiusā, nevis piesārņojuma robežu.",
    "https://data.gov.lv/dati/dataset/piesarnotas-un-potenciali-piesarnotas-vietas",
    "LVĢMC / VVD · 2024-10 · CC0",
  ),
  degradedBuildings: snapshot(
    "degradedBuildings",
    "Degradētas būves · Rīga",
    "Rīgas pašvaldības klasificētās A, B un C kategorijas būves. Avots atjaunojas reizi mēnesī; izvērtējamās būves netiek uzdotas par klasificētām. Nav visas Latvijas vai BVKB ēku uzraudzības reģistrs.",
    "https://georiga.eu/atvertie-dati/vidi-degradejosas-buves-un-teritorijas/",
    "Rīgas pašvaldība / GEO RĪGA · CC BY 4.0 · kartes attēlojums pielāgots",
  ),
};
export type EnvironmentLayerKind = keyof typeof MAP_ENVIRONMENT;

function text(value: unknown): string | null {
  if (typeof value !== "string" && typeof value !== "number") return null;
  const result = String(value).trim();
  return result && result !== "Null" ? result.slice(0, 500) : null;
}

export function parseEnvironmentInspection(
  kind: EnvironmentLayerKind,
  data: unknown,
): OverlayInspection {
  if (
    !data ||
    typeof data !== "object" ||
    !("features" in data) ||
    !Array.isArray(data.features)
  )
    throw new Error("Nederīga vides datu atbilde");
  const items = data.features.slice(0, 6).map((feature, index) => {
    if (
      !feature ||
      typeof feature !== "object" ||
      !feature.properties ||
      typeof feature.properties !== "object"
    )
      throw new Error("Nederīga vides datu atbilde");
    const p = feature.properties;
    const facts: { label: string; value: string }[] = [];
    const category = text(p.category);
    if (category) facts.push({ label: "Trokšņa kategorija", value: category });
    for (const [field, label] of [
      ["measuretime_beginposition", "Perioda sākums"],
      ["measuretime_endposition", "Perioda beigas"],
    ]) {
      const value = text(p[field]);
      if (value) facts.push({ label, value });
    }
    if (kind.startsWith("flood"))
      facts.push({
        label: "Scenārijs",
        value: `${MAP_ENVIRONMENT[kind].label} varbūtība gadā · 3. cikls`,
      });
    return {
      id: `${kind}-${text(p.objectid) ?? index}`,
      title: MAP_ENVIRONMENT[kind].label,
      facts,
    };
  });
  return { items, limited: data.features.length > 6 };
}

export async function inspectEnvironment(
  kind: EnvironmentLayerKind,
  lng: number,
  lat: number,
  signal: AbortSignal,
): Promise<OverlayInspection> {
  if (
    !Number.isFinite(lng) ||
    !Number.isFinite(lat) ||
    Math.abs(lng) > 180 ||
    Math.abs(lat) >= 85.051129
  )
    throw new Error("Nederīgas koordinātas");
  const source = MAP_ENVIRONMENT[kind];
  if (!source.endpoint) {
    const response = await fetch(
      `/api/v1/map/environment/${kind}/inspect?${new URLSearchParams({ lng: String(lng), lat: String(lat) })}`,
      { signal },
    );
    if (!response.ok) throw new Error("Vides dati pašlaik nav pieejami");
    return response.json();
  }
  const x = (lng * 20037508.342789244) / 180;
  const y = Math.log(Math.tan(((90 + lat) * Math.PI) / 360)) * 6378137;
  const params = new URLSearchParams({
    SERVICE: "WMS",
    VERSION: "1.1.1",
    REQUEST: "GetFeatureInfo",
    LAYERS: source.layer,
    QUERY_LAYERS: source.layer,
    STYLES: "",
    SRS: "EPSG:3857",
    BBOX: [x - 32, y - 32, x + 32, y + 32].join(","),
    WIDTH: "256",
    HEIGHT: "256",
    X: "128",
    Y: "128",
    INFO_FORMAT: "application/geojson",
    FEATURE_COUNT: "7",
  });
  const response = await fetch(`${source.endpoint}?${params}`, { signal });
  if (!response.ok) throw new Error("Vides dati pašlaik nav pieejami");
  return parseEnvironmentInspection(kind, await response.json());
}
