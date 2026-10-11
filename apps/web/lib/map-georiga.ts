import type { OverlayInspection } from "./map-overlays.ts";

/** GEO RĪGA open datasets, imported by atlas.import_georiga and served as local vector tiles. */
export const GEORIGA_ATTRIBUTION = "© GEO RĪGA · CC BY 4.0";
export const GEORIGA_MANIFEST = "/api/v1/map/georiga/manifest";
const PAGE = "https://georiga.eu/atvertie-dati/";
const LINK_HOSTS = new Set([
  "apkaimes.lv",
  "www.rdpad.lv",
  "rdpad.lv",
  "geolatvija.lv",
]);

const layer = (
  label: string,
  group: string,
  page: string,
  minzoom: number,
  description: string,
) => ({
  type: "vector" as const,
  label,
  group,
  minzoom,
  inspectable: true,
  sourceUrl: `${PAGE}${page}/`,
  attribution: GEORIGA_ATTRIBUTION,
  description,
});

const NOISE_NOTE =
  "GEO RĪGA trokšņa kartēšanas dati, dB(A). 2021. gada diennakts (Ldvn) un nakts karte jau ir slānī “Troksnis Rīgā”; šeit — 2021. gada dienas un vakara rādītāji un 2018. gada karte salīdzinājumam. Ārpus kontūrām līmenis nav noteikts.";
const noise = (label: string) =>
  layer(label, "Riski un vide", "troksnu-kartesanas-dati", 9, NOISE_NOTE);

export const GEORIGA_LAYERS = {
  rigaNeighbourhoods: layer(
    "Rīgas apkaimes",
    "Pašvaldība",
    "apkaimes",
    8,
    "Pašvaldības publicētās 58 Rīgas apkaimju robežas. Apkaimēm nav administratīvas teritorijas statusa.",
  ),
  rigaDistricts: layer(
    "Priekšpilsētas un pilsētas robeža",
    "Pašvaldība",
    "rigas-un-rigas-priekspilsetu-robezas",
    8,
    "Rīgas valstspilsētas administratīvā robeža un sešas priekšpilsētas vai rajoni ar izpilddirekciju.",
  ),
  rigaStreets: layer(
    "Ielas un nosaukumu lēmumi",
    "Pašvaldība",
    "ielas-adreses",
    11,
    "Pašvaldības ielu viduslīniju plāns ar nosaukumiem. Izceltas ielas, kurām avotā norādīts domes lēmums par nosaukuma piešķiršanu vai pārdēvēšanu. Adrešu punktus nedublējam — tos jau rāda VZD adrešu reģistrs.",
  ),
  rigaMunicipalLand: layer(
    "Pašvaldības zeme",
    "Pašvaldība",
    "rigas-pasvaldibas-zemes",
    10,
    "Pašvaldībai piederošās, piekritīgās un daļēji piederošās zemes vienības ar kadastra datiem. Piekritīga zeme vēl var nebūt ierakstīta zemesgrāmatā. Tie ir pašvaldības publicēti dati, nevis zemesgrāmatas izraksts.",
  ),
  rigaMunicipalBuildings: layer(
    "Pašvaldības būves",
    "Pašvaldība",
    "rigas-pasvaldibas-buves",
    11,
    "Pašvaldībai piederošās būves un daļēji piederošās (privatizācijai nodotās) dzīvojamās mājas un ar tām saistītās būves ar domājamām daļām.",
  ),
  rigaMunicipalDeals: layer(
    "Pašvaldības darījumi ar īpašumu",
    "Pašvaldība",
    "rigas-pasvaldibas-darijumi-ar-nekustamo-ipasumu",
    10,
    "Pašvaldības aktīvie līgumi: iznomātie un nomātie īpašumi, kā arī pārdošanas vai iegādes procesā esošie. Fiziskas personas avots publicē bez vārda. Vienam objektam var būt vairāki līgumi.",
  ),
  rigaFunctionLand: layer(
    "Funkcijām nepieciešamā zeme",
    "Pašvaldība",
    "funkcijam-nepieciesamas-zemes-vienibas",
    10,
    "Zemes vienības, kuras ar domes lēmumu atzītas par pašvaldības funkciju izpildei nepieciešamām, ar funkciju un lēmuma numuru.",
  ),
  rigaFunctionBuildings: layer(
    "Funkcijām nepieciešamās būves",
    "Pašvaldība",
    "funkcijam-nepieciesamas-buves",
    11,
    "Būves, kuras ar domes lēmumu atzītas par pašvaldības funkciju izpildei nepieciešamām, ar funkciju un lēmuma numuru.",
  ),
  rigaEducationGrounds: layer(
    "Iestāžu lietošanā nodotās teritorijas",
    "Pašvaldība",
    "izglitibas-kulturas-un-sporta-iestazu-lietosana-nodotas-teritorijas",
    10,
    "Teritorijas, kas nodotas izglītības, kultūras un sporta iestāžu lietošanā.",
  ),
  rigaInvestment: layer(
    "Investīciju plāna projekti",
    "Pašvaldība",
    "investiciju-plans",
    10,
    "Rīgas investīciju plāna projekti ar statusu, prioritāti, indikatīvo summu un plānoto periodu. Summa ir plānota, nevis faktiski izlietota.",
  ),
  rigaPublicSpaceProjects: layer(
    "Ārtelpas un mobilitātes projekti",
    "Pašvaldība",
    "artelpas-un-mobilitates-departamenta-istenotie-projekti",
    10,
    "Ārtelpas un mobilitātes departamenta īstenotie projekti: ielu un ietvju atjaunošana, labiekārtojums, gājēju pārejas, tilti.",
  ),
  rigaSmartCity: layer(
    "Viedpilsētas pilotteritorijas",
    "Pašvaldība",
    "viedpilsetas-pilotteritorijas",
    8,
    "Rīgas viedpilsētas pilotteritorijas.",
  ),
  rigaPosters: layer(
    "Afišu stabi un stendi",
    "Pašvaldība",
    "afisu-stendi-un-stabi",
    10,
    "Pašvaldības afišu stabi, stendi un lielstendi ar afišu vietu skaitu un izmēriem.",
  ),
  rigaAdSites: layer(
    "Izsolītās reklāmas vietas",
    "Pašvaldība",
    "izsolitas-tikla-reklamas-objektu-vietas-uz-pasvaldibas-zemes",
    10,
    "Izsolītās tīkla reklāmas objektu vietas uz pašvaldības zemes: nomnieks, izvietošanas stāvoklis un objektu kodi.",
  ),
  rigaStopShelters: layer(
    "Pieturu nojumes ar reklāmu",
    "Pašvaldība",
    "sabiedriska-transporta-pieturvietu-nojumes",
    10,
    "Sabiedriskā transporta pieturvietu nojumes ar reklāmas vietām: izsolēs nodotās vietas un Rīgas satiksmes līguma pieturvietas.",
  ),
  rigaGeodetic: layer(
    "Vietējais ģeodēziskais tīkls",
    "Pašvaldība",
    "geodeziskie-tikli",
    11,
    "Rīgas vietējā ģeodēziskā tīkla punkti ar stāvokli un apsekošanas gadu, tīkla shēma un punktu aizsargjoslas. Iznīcināti punkti attēloti gaiši.",
  ),
  rigaRedLines: layer(
    "Ielu sarkanās līnijas",
    "Teritorijas plānojums",
    "sarkanas-linijas",
    11,
    "Spēkā esošajos teritorijas plānojumos, lokālplānojumos un detālplānojumos noteiktās Rīgas ielu sarkanās līnijas — robeža starp ielas izbūvei nepieciešamo un apbūvējamo teritoriju.",
  ),
  rigaZoningFloors: layer(
    "Rīgas zonējums un stāvu skaits",
    "Teritorijas plānojums",
    "rigas-teritorijas-planojums-speka",
    10,
    "Rīgas teritorijas plānojuma (īstenojams no 16.02.2023.) funkcionālais zonējums ar avotā norādīto atļauto stāvu skaitu vai augstumu. Papildina TAPIS zonējumu; noteicošs ir apstiprinātais plānojums.",
  ),
  rigaPlanAreas: layer(
    "Perimetrālā apbūve un citas teritorijas",
    "Teritorijas plānojums",
    "rigas-teritorijas-planojums-speka",
    10,
    "Rīgas plānojuma perimetrālās apbūves teritorijas (RTIAN 14. pielikums) un citas teritorijas. Plānojuma TIN un apgrūtinājumi jau redzami TAPIS slāņos.",
  ),
  rigaHistoricUse: layer(
    "Vēsturiskā centra izmantošana",
    "Teritorijas plānojums",
    "rigas-vesturiska-centra-un-ta-aizsardzibas-zonas-teritorijas-planojums",
    10,
    "Rīgas vēsturiskā centra un tā aizsardzības zonas teritorijas plānojuma plānotā (atļautā) izmantošana, plānotie objekti un UNESCO un kultūras pieminekļa robežas.",
  ),
  rigaHistoricRules: layer(
    "Vēsturiskā centra apbūves noteikumi",
    "Teritorijas plānojums",
    "rigas-vesturiska-centra-un-ta-aizsardzibas-zonas-teritorijas-planojums",
    11,
    "Vēsturiskā centra apbūves veidošanas pamatnosacījumi: būvlaides, perimetrālā un brīvstāvošā apbūve ar stāvu skaitu, kultūrvēsturiski nozīmīgas frontes un teritorijas, pagalmi un priekšdārzi.",
  ),
  rigaStructures: layer(
    "Būves (Rīgas topogrāfiskais plāns)",
    "Būvniecība",
    "buves-rigas-valstspilsetas-administrativaja-teritorija",
    13,
    "Rīgas būvju datubāze pēc topogrāfiskā plāna un izpildmērījumiem: kontūra, konstrukcija un stāvu skaits. Tas nav kadastrs — kadastra ēkas ir slānī “Ēkas”.",
  ),
  rigaDemolished: layer(
    "Nojauktās būves",
    "Būvniecība",
    "buves-rigas-valstspilsetas-administrativaja-teritorija",
    12,
    "Būves, kas dabā vairs nav, ar dzēšanas datumu un pamatojumu (piem., izziņa par būves neesību).",
  ),
  rigaStreetWorks: layer(
    "Ielu seguma remontdarbi",
    "Transports",
    "amd-ielu-seguma-remontdarbi",
    10,
    "Ārtelpas un mobilitātes departamenta ielu seguma remontdarbi: grants ielu virsmas apstrāde un asfaltēto ielu remonts ar statusu.",
  ),
  rigaScooters: layer(
    "Elektroskrejriteņu noteikumi",
    "Transports",
    "elektroskrejritenu-izmantosanas-nosacijumi",
    10,
    "Elektroskrejriteņu stāvvietas, novietošanas aizlieguma un samazināta ātruma zonas Rīgā.",
  ),
  rigaPolice: layer(
    "Pašvaldības policija un glābēji",
    "Drošība",
    "rigas-valstspilsetas-pasvaldibas-policijas-parvaldes-un-strukturvienibas",
    9,
    "Rīgas pašvaldības policijas pārvalžu teritorijas, struktūrvienības un glābšanas stacijas. Ārkārtas gadījumā zvani 112.",
  ),
  rigaEvacuation: layer(
    "Evakuācijas pulcēšanās vietas",
    "Drošība",
    "evakuacijas-pulcesanas-vietas",
    10,
    "Pašvaldības noteiktās evakuācijas pulcēšanās vietas. Atkarībā no apdraudējuma var tikt noteiktas citas vietas — seko oficiālajiem paziņojumiem.",
  ),
  rigaTrees: layer(
    "Rīgas dižkoki",
    "Daba un mežs",
    "rigas-dizkoku-datubaze",
    10,
    "Rīgas vietējas nozīmes aizsargājamie koki saskaņā ar Rīgas domes saistošajiem noteikumiem Nr. 154. Valsts nozīmes dižkoki ir slānī “Dižkoki un citi vērtīgie koki”.",
  ),
  rigaWaste: layer(
    "Atkritumu šķirošana un zonas",
    "Apkārtne",
    "atkritumu-apsaimniekosana",
    9,
    "Šķiroto atkritumu punkti, bīstamo atkritumu pieņemšanas vietas un sadzīves atkritumu apsaimniekošanas zonas ar apsaimniekotāju.",
  ),
  rigaNoise2021Day: noise("Troksnis 2021 · diena"),
  rigaNoise2021Evening: noise("Troksnis 2021 · vakars"),
  rigaNoise2018Lden: noise("Troksnis 2018 · diennakts"),
  rigaNoise2018Day: noise("Troksnis 2018 · diena"),
  rigaNoise2018Evening: noise("Troksnis 2018 · vakars"),
  rigaNoise2018Night: noise("Troksnis 2018 · nakts"),
  rigaHeatingEfficiency: layer(
    "Daudzdzīvokļu māju apkures klase",
    "Mājokļa izmaksas",
    "rigas-daudzdzivoklu-dzivojamo-eku-energoefektivitates-raditaji-apkurei",
    10,
    "Rīgas enerģētikas aģentūras noteiktā apkures energoefektivitātes klase daudzdzīvokļu mājām ar centralizēto siltumapgādi (vidējais patēriņš 3–5 gados). Neaizstāj ēkas energosertifikātu; nekrāsota ēka nenozīmē sliktu klasi.",
  ),
  rigaRenovated: layer(
    "Renovētās daudzdzīvokļu mājas",
    "Mājokļa izmaksas",
    "renoveto-eku-energoefektivitate",
    10,
    "Renovētās daudzdzīvokļu mājas: finansējums, izmaksas, patēriņš pirms un pēc, veiktie darbi. Avota nulles vērtības nozīmē, ka dati nav norādīti, tāpēc tās nerādām.",
  ),
  rigaHeatZones: layer(
    "Siltumapgādes veida zonas",
    "Mājokļa izmaksas",
    "teritorialas-zonas-siltumapgades-veida-izvelei",
    9,
    "Rīgas domes saistošo noteikumu Nr. RD-24-260-sn zonas: I zonā tikai centralizētā vai bezemisiju siltumapgāde, II zonā aizliegts jauns cietā kurināmā katls, III zonā risinājumu izvēlas noteiktā secībā.",
  ),
};

export type GeorigaKind = keyof typeof GEORIGA_LAYERS;

const FILL: Partial<Record<string, number>> = {
  rigaNeighbourhoods: 0.05,
  rigaDistricts: 0.04,
  rigaSmartCity: 0.12,
  rigaZoningFloors: 0.55,
  rigaHistoricUse: 0.55,
  rigaHeatingEfficiency: 0.75,
  rigaRenovated: 0.65,
  rigaStructures: 0.55,
  rigaDemolished: 0.45,
  rigaHeatZones: 0.35,
};
const BOUNDARIES = new Set(["rigaNeighbourhoods", "rigaDistricts"]);

/** Paint for a GEO RĪGA vector layer; colours come from each feature. */
export function georigaStyle(kind: string) {
  return {
    fillOpacity: kind.startsWith("rigaNoise") ? 0.5 : (FILL[kind] ?? 0.3),
    // Boundaries and line datasets need a visible stroke; area outlines stay
    // thin. Each pair is [lines, polygon outlines] at zoom 10 and 16.
    lineWidth: BOUNDARIES.has(kind)
      ? [
          [1, 1],
          [2.4, 2.4],
        ]
      : [
          [0.8, 0.3],
          [2.6, 1],
        ],
    lineOpacity: kind.startsWith("rigaNoise") ? 0.35 : 0.9,
    radius: [2.2, 5.5],
  };
}
export const GEORIGA_KINDS = Object.keys(GEORIGA_LAYERS) as GeorigaKind[];
export function isGeorigaLayer(kind: string): kind is GeorigaKind {
  return Object.hasOwn(GEORIGA_LAYERS, kind);
}

/** Additional noise maps: one panel entry, one map at a time. */
export const GEORIGA_NOISE = [
  { kind: "rigaNoise2021Day", label: "2021 · diena (7–19)" },
  { kind: "rigaNoise2021Evening", label: "2021 · vakars (19–23)" },
  { kind: "rigaNoise2018Lden", label: "2018 · diennakts" },
  { kind: "rigaNoise2018Day", label: "2018 · diena (7–19)" },
  { kind: "rigaNoise2018Evening", label: "2018 · vakars (19–23)" },
  { kind: "rigaNoise2018Night", label: "2018 · nakts (23–7)" },
] as const satisfies readonly { kind: GeorigaKind; label: string }[];
export const GEORIGA_NOISE_KINDS: readonly string[] = GEORIGA_NOISE.map(
  (item) => item.kind,
);

export function georigaNoiseSelection(
  layers: Readonly<Partial<Record<string, boolean>>>,
) {
  const selected = GEORIGA_NOISE.find((item) => layers[item.kind]);
  return {
    enabled: !!selected,
    kind: (selected ?? GEORIGA_NOISE[0]).kind as GeorigaKind,
  };
}

/** Switching the map clears the other GEO RĪGA noise variants only. */
export function selectGeorigaNoise<T extends Partial<Record<string, boolean>>>(
  layers: T,
  kind: string,
  enabled = true,
): T {
  const next: Partial<Record<string, boolean>> = { ...layers };
  for (const item of GEORIGA_NOISE_KINDS) next[item] = false;
  if (GEORIGA_NOISE_KINDS.includes(kind)) next[kind] = enabled;
  return next as T;
}

const clip = (value: unknown, limit = 600) =>
  typeof value === "string" ? value.trim().slice(0, limit) : "";

export function officialLink(value: unknown): string | undefined {
  const text = clip(value, 500);
  if (!text) return undefined;
  try {
    const url = new URL(text);
    return url.protocol === "https:" &&
      LINK_HOSTS.has(url.hostname) &&
      !url.username &&
      !url.port
      ? url.href
      : undefined;
  } catch {
    return undefined;
  }
}

type Item = OverlayInspection["items"][number];
function parseItems(raw: unknown, limit: number): Item[] {
  if (!Array.isArray(raw)) throw new Error("Nederīga atbilde");
  return raw.slice(0, limit).map((entry, index) => {
    if (!entry || typeof entry !== "object")
      throw new Error("Nederīgs ieraksts");
    const record = entry as Record<string, unknown>;
    const facts = Array.isArray(record.facts) ? record.facts : [];
    const url = officialLink(record.url);
    return {
      id: clip(record.id, 200) || String(index),
      title: clip(record.title, 300) || "Ieraksts",
      facts: facts.slice(0, 30).flatMap((fact) => {
        if (!fact || typeof fact !== "object") return [];
        const { label, value } = fact as Record<string, unknown>;
        const text = clip(value);
        return clip(label, 120) && text
          ? [{ label: clip(label, 120), value: text }]
          : [];
      }),
      ...(url ? { url } : {}),
    };
  });
}

export function parseGeorigaInspection(raw: unknown): OverlayInspection {
  if (!raw || typeof raw !== "object") throw new Error("Nederīga atbilde");
  const body = raw as Record<string, unknown>;
  return { items: parseItems(body.items, 6), limited: body.limited === true };
}

export async function inspectGeoriga(
  kind: GeorigaKind,
  lng: number,
  lat: number,
  zoom: number,
  signal: AbortSignal,
): Promise<OverlayInspection> {
  const params = new URLSearchParams({
    lng: lng.toFixed(7),
    lat: lat.toFixed(7),
    zoom: zoom.toFixed(2),
  });
  const response = await fetch(
    `/api/v1/map/georiga/inspect/${kind}?${params}`,
    { signal },
  );
  if (!response.ok) throw new Error("GEO RĪGA dati pašlaik nav pieejami");
  return parseGeorigaInspection(await response.json());
}

export type RigaPropertyGroup = {
  kind: string;
  label: string;
  items: Item[];
  limited: boolean;
  source: {
    title: string;
    url?: string;
    publishedAt: string;
    fetchedAt: string;
  };
};
export type RigaPropertyFacts = {
  designation: string;
  available: boolean;
  groups: RigaPropertyGroup[];
};

/** Exact-designation municipal facts; any other identity is rejected. */
export function parseRigaPropertyFacts(
  raw: unknown,
  designation: string,
): RigaPropertyFacts {
  if (!raw || typeof raw !== "object") throw new Error("Nederīga atbilde");
  const body = raw as Record<string, unknown>;
  if (body.designation !== designation || !Array.isArray(body.groups))
    throw new Error("Nederīga atbilde");
  return {
    designation,
    available: body.available === true,
    groups: body.groups.slice(0, 12).map((entry) => {
      const group = (entry ?? {}) as Record<string, unknown>;
      const source = (group.source ?? {}) as Record<string, unknown>;
      const url = clip(source.url, 300);
      return {
        kind: clip(group.kind, 60),
        label: clip(group.label, 160) || "GEO RĪGA",
        items: parseItems(group.items, 40),
        limited: group.limited === true,
        source: {
          title: clip(source.title, 160),
          ...(url.startsWith(PAGE) ? { url } : {}),
          publishedAt: clip(source.publishedAt, 40),
          fetchedAt: clip(source.fetchedAt, 40),
        },
      };
    }),
  };
}

export async function fetchRigaPropertyFacts(
  designation: string,
  signal: AbortSignal,
): Promise<RigaPropertyFacts> {
  if (!/^(\d{11}|\d{14}|\d{15}|\d{17})$/.test(designation))
    throw new Error("Nederīgs kadastra apzīmējums");
  const response = await fetch(`/api/v1/map/georiga/property/${designation}`, {
    signal,
  });
  if (!response.ok) throw new Error("GEO RĪGA dati pašlaik nav pieejami");
  return parseRigaPropertyFacts(await response.json(), designation);
}
