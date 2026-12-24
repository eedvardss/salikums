import {
  assertMercatorPoint,
  gatewayInfo,
  gatewayLegend,
  type OverlayInspection,
} from "./map-overlays.ts";

// Official per-layer WMS EX_GeographicBoundingBox, verified 2026-10-02.
// Avoid asking the Riga noise services to render unrelated regions of Latvia.
const NOISE_BOUNDS: Record<string, [number, number, number, number]> = {
  noiseRiga: [23.901978, 56.849429, 24.384704, 57.095034],
  noiseRigaNight: [23.901906, 56.849422, 24.384946, 57.095648],
  noiseRail: [24.018644, 56.803331, 24.640481, 56.962299],
  noiseAirport: [23.89329, 56.823732, 24.047757, 57.033351],
  noiseRigaRoad: [23.902227, 56.849951, 24.384716, 57.095008],
  noiseRigaRoadNight: [23.90202, 56.849453, 24.384747, 57.095021],
  noiseRigaRail: [23.932615, 56.849422, 24.384406, 57.091112],
  noiseRigaRailNight: [23.932578, 56.8494, 24.384456, 57.091131],
  noiseRigaAirport: [23.934819, 56.929452, 24.034685, 57.048622],
  noiseRigaAirportNight: [23.927837, 56.928048, 24.040758, 57.054042],
  noiseRigaIndustry: [23.939746, 56.868273, 24.304918, 57.070527],
  noiseRigaIndustryNight: [23.930328, 56.867434, 24.306195, 57.076365],
  noiseRailNight: [24.024721, 56.810855, 24.636873, 56.958864],
  noiseAirportNight: [23.869447, 56.809232, 24.064098, 57.05745],
};

/** Official LVĢMC/ĢEO WMS layer; tiles, legend and point information come
 * through our server (atlas.maps.context.tiles, atlas.maps.context.gateway). */
function wms(
  kind: string,
  label: string,
  description: string,
  catalogue: string,
) {
  return {
    gateway: true,
    label,
    description,
    group: "Riski un vide",
    inspectable: true,
    sourceUrl: `https://data.gov.lv/dati/dataset/${catalogue}`,
    attribution: "LVĢMC / ĢEO Latvija · CC0",
    tileUrl: `/api/v1/map/context/${kind}/{z}/{x}/{y}.png?v=1`,
    legendUrl: gatewayLegend(kind) as string | undefined,
    minzoom: 4,
    maxzoom: 19,
    bounds: NOISE_BOUNDS[kind],
  };
}
function rigaNoise(kind: string, source: string, night = false) {
  return wms(
    kind,
    `${source} Rīgā · ${night ? "nakts" : "Lden"}`,
    `Rīgas aglomerācijas ${source.toLocaleLowerCase("lv-LV")}, 2021. gada modelis. ${night ? "Nakts rādītājs Lnight" : "Diennakts rādītājs Lden"}, dB. Avotu dalījums pieejams tikai Rīgas aglomerācijā; ārpus kontūrām līmenis nav noteikts.`,
    "stratisks-troku-kartes-wms2",
  );
}

function snapshot(
  kind: string,
  label: string,
  description: string,
  sourceUrl: string,
  attribution: string,
) {
  return {
    gateway: false,
    label,
    description,
    group: "Riski un vide",
    inspectable: true,
    sourceUrl,
    attribution,
    tileUrl: `/api/v1/map/environment/${kind}/{z}/{x}/{y}.png`,
    legendUrl: undefined as string | undefined,
    maxzoom: 19,
    minzoom: 4,
  };
}

/** Sources and positive spatial probes were checked on 2026-10-01 (internal review notes). */
export const MAP_ENVIRONMENT = {
  floodSea: wms(
    "floodSea",
    "Jūras plūdi · 1%",
    "Jūras vējuzplūdi, 3. cikls: 1% varbūtība gadā (100 gadu scenārijs). Tas nav visu plūdu veidu vai konkrēta gada prognozes slānis.",
    "3-cikla-latvijas-pldu-postjumu-vietu-un-pldu-riska-kartes-wms2",
  ),
  floodSpring: wms(
    "floodSpring",
    "Pavasara plūdi · 1%",
    "Pavasara palu applūšana, 3. cikls: 1% varbūtība gadā. Modelētais scenārijs nav aktuāls brīdinājums vai drošības garantija ārpus iekrāsotajām teritorijām.",
    "3-cikla-latvijas-pldu-postjumu-vietu-un-pldu-riska-kartes-wms1",
  ),
  floodIce: wms(
    "floodIce",
    "Ledus plūdi · 1%",
    "Ledus sastrēgumu applūšana, 3. cikls: 1% varbūtība gadā. Tiek attēlotas avotā kartētās teritorijas; tukšs slānis nenozīmē riska neesamību.",
    "3-cikla-latvijas-pldu-postjumu-vietu-un-pldu-riska-kartes-wms",
  ),
  noiseRiga: rigaNoise("noiseRiga", "Visu avotu troksnis"),
  noiseRigaNight: rigaNoise("noiseRigaNight", "Visu avotu troksnis", true),
  noiseRigaRoad: rigaNoise("noiseRigaRoad", "Autoceļu troksnis"),
  noiseRigaRoadNight: rigaNoise(
    "noiseRigaRoadNight",
    "Autoceļu troksnis",
    true,
  ),
  noiseRigaRail: rigaNoise("noiseRigaRail", "Dzelzceļa troksnis"),
  noiseRigaRailNight: rigaNoise(
    "noiseRigaRailNight",
    "Dzelzceļa troksnis",
    true,
  ),
  noiseRigaAirport: rigaNoise("noiseRigaAirport", "Lidostas troksnis"),
  noiseRigaAirportNight: rigaNoise(
    "noiseRigaAirportNight",
    "Lidostas troksnis",
    true,
  ),
  noiseRigaIndustry: rigaNoise("noiseRigaIndustry", "Rūpniecības troksnis"),
  noiseRigaIndustryNight: rigaNoise(
    "noiseRigaIndustryNight",
    "Rūpniecības troksnis",
    true,
  ),
  noiseRail: wms(
    "noiseRail",
    "Dzelzceļa troksnis",
    "Galveno dzelzceļu stratēģiskais trokšņa rādītājs Lden, dB; 2021. gada modelis. Slānis neaptver visu dzelzceļa tīklu.",
    "stratisks-troku-kartes-wms",
  ),
  noiseAirport: wms(
    "noiseAirport",
    "Lidostas troksnis",
    "Lidostas stratēģiskais trokšņa rādītājs Lden, dB; 2022. gada modelis. Modelētais ilgtermiņa troksnis kartētajā teritorijā.",
    "stratisks-troku-kartes-wms4",
  ),
  noiseRailNight: wms(
    "noiseRailNight",
    "Dzelzceļa troksnis · nakts",
    "Galveno dzelzceļu stratēģiskais nakts trokšņa rādītājs Lnight, dB; 2021. gada modelis. Slānis neaptver visu dzelzceļa tīklu; ārpus kontūrām līmenis nav noteikts.",
    "stratisks-troku-kartes-wms",
  ),
  noiseAirportNight: wms(
    "noiseAirportNight",
    "Lidostas troksnis · nakts",
    "Lidostas stratēģiskais nakts trokšņa rādītājs Lnight, dB; 2022. gada modelis. Ārpus kartētajām kontūrām trokšņa līmenis nav noteikts.",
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
  assertMercatorPoint(lng, lat);
  const unavailable = "Vides dati pašlaik nav pieejami";
  if (MAP_ENVIRONMENT[kind].gateway)
    return parseEnvironmentInspection(
      kind,
      await gatewayInfo(kind, lng, lat, signal, unavailable),
    );
  const response = await fetch(
    `/api/v1/map/environment/${kind}/inspect?${new URLSearchParams({ lng: String(lng), lat: String(lat) })}`,
    { signal },
  );
  if (!response.ok) throw new Error(unavailable);
  return response.json();
}
