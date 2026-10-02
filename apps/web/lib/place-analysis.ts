import { MAP_ENVIRONMENT, type EnvironmentLayerKind } from "./map-environment";
import { MAP_OVERLAYS, type MapOverlayKind } from "./map-overlays";
import { NATURE_OVERLAYS, type NatureOverlayKind } from "./map-nature";
import { inspectMapLayer } from "./map-catalog";
import { inspectCadastre } from "./map-layers";
import { buildingFacts } from "./map-property";
import {
  bboxAround,
  buildSignals,
  coverage,
  formatDate,
  noiseSeverity,
  parseNoiseCategory,
  parseTransactions,
  summariseTransactions,
  type Check,
  type CheckItem,
  type Fact,
  type Signal,
} from "./place-signals";

export type PlacePoint = { lng: number; lat: number };
export type PlaceAnalysis = {
  point: PlacePoint;
  parcel: { reference: string; area: number | null } | null;
  building: { reference: string; facts: Fact[] } | null;
  energy: { class: string; issued: string; valid: boolean } | null;
  checks: Check[];
  signals: Signal[];
  coverage: ReturnType<typeof coverage>;
  /** Checks still running. */
  pending: number;
  finished: boolean;
};

type Result = Pick<Check, "status" | "summary" | "items" | "severity"> & {
  limited?: boolean;
};
type Definition = {
  id: string;
  group: Check["group"];
  label: string;
  source: Check["source"];
  caveat?: string;
  run: (point: PlacePoint, signal: AbortSignal) => Promise<Result>;
};

const found = (
  summary: string,
  items: CheckItem[],
  severity: Check["severity"],
  limited = false,
): Result => ({ status: "found", summary, items, severity, limited });
const clear = (summary = "Šajā punktā ieraksta nav"): Result => ({
  status: "clear",
  summary,
  items: [],
  severity: 0,
});
const outside = (): Result => ({
  status: "outside",
  summary: "Ārpus avota kartētā tvēruma",
  items: [],
  severity: 0,
});

function inside(bounds: number[] | undefined, p: PlacePoint) {
  return (
    !bounds ||
    (p.lng >= bounds[0] &&
      p.lat >= bounds[1] &&
      p.lng <= bounds[2] &&
      p.lat <= bounds[3])
  );
}

const fact = (item: CheckItem, label: string) =>
  item.facts.find((f) => f.label === label)?.value;

const planning = (
  kind: MapOverlayKind,
  label: string,
  severity: Check["severity"],
  summarise: (items: CheckItem[]) => string,
): Definition => ({
  id: kind,
  group: "Plānojums",
  label,
  source: {
    name: "TAPIS / VDAA",
    url: MAP_OVERLAYS[kind].sourceUrl,
  },
  caveat: MAP_OVERLAYS[kind].description,
  run: async (point, signal) => {
    const { items, limited } = await inspectMapLayer(
      kind,
      point.lng,
      point.lat,
      signal,
    );
    return items.length
      ? found(summarise(items), items, severity, limited)
      : clear();
  },
});

const flood = (kind: EnvironmentLayerKind, label: string): Definition => ({
  id: kind,
  group: "Vide un riski",
  label,
  source: { name: "LVĢMC", url: MAP_ENVIRONMENT[kind].sourceUrl },
  caveat: MAP_ENVIRONMENT[kind].description,
  run: async (point, signal) => {
    const { items, limited } = await inspectMapLayer(
      kind,
      point.lng,
      point.lat,
      signal,
    );
    return items.length
      ? found(
          `Atrodas applūstošā teritorijā — ${label.toLowerCase()}`,
          items,
          3,
          limited,
        )
      : clear("Šajā punktā modelētu plūdu nav");
  },
});

const noise = (
  kind: EnvironmentLayerKind,
  label: string,
  period: "day" | "night",
): Definition => ({
  id: kind,
  group: "Vide un riski",
  label,
  source: { name: "LVĢMC", url: MAP_ENVIRONMENT[kind].sourceUrl },
  caveat: MAP_ENVIRONMENT[kind].description,
  run: async (point, signal) => {
    if (!inside((MAP_ENVIRONMENT[kind] as { bounds?: number[] }).bounds, point))
      return outside();
    const { items, limited } = await inspectMapLayer(
      kind,
      point.lng,
      point.lat,
      signal,
    );
    const category = items
      .map((item) => fact(item, "Trokšņa kategorija") ?? "")
      .filter(Boolean)
      .sort()
      .pop();
    const parsed = category ? parseNoiseCategory(category) : null;
    return category
      ? found(
          `${label}: ${parsed ? parsed.label : category}`,
          items,
          noiseSeverity(period, category),
          limited,
        )
      : clear("Šajā punktā modelēta trokšņa nav");
  },
});

const environmentPoint = (
  kind: EnvironmentLayerKind,
  label: string,
  foundSummary: string,
  severity: Check["severity"],
): Definition => ({
  id: kind,
  group: "Vide un riski",
  label,
  source: {
    name: "VVD / Rīgas pašvaldība",
    url: MAP_ENVIRONMENT[kind].sourceUrl,
  },
  caveat: MAP_ENVIRONMENT[kind].description,
  run: async (point, signal) => {
    const { items, limited } = await inspectMapLayer(
      kind,
      point.lng,
      point.lat,
      signal,
    );
    return items.length
      ? found(foundSummary, items, severity, limited)
      : clear();
  },
});

const nature = (
  kind: NatureOverlayKind,
  label: string,
  foundSummary: string,
  severity: Check["severity"],
): Definition => ({
  id: kind,
  group: "Daba un mežs",
  label,
  source: { name: "DAP / VMD", url: NATURE_OVERLAYS[kind].sourceUrl },
  caveat: NATURE_OVERLAYS[kind].description,
  run: async (point, signal) => {
    const { items, limited } = await inspectMapLayer(
      kind,
      point.lng,
      point.lat,
      signal,
    );
    return items.length
      ? found(foundSummary, items, severity, limited)
      : clear();
  },
});

async function propertyLayer(
  kind: string,
  bbox: string,
  zoom: number,
  limit: number,
  signal: AbortSignal,
) {
  const response = await fetch(
    `/api/v1/map/property-layers/${kind}?${new URLSearchParams({ bbox, zoom: String(zoom), limit: String(limit) })}`,
    { signal },
  );
  if (!response.ok) throw new Error("Avots nav pieejams");
  return (await response.json()) as {
    features?: unknown[];
    total?: number;
    aggregates?: boolean;
  };
}

const transactions = (
  kind: "apartmentTransactions" | "houseTransactions" | "landTransactions",
  label: string,
  source: string,
): Definition => ({
  id: kind,
  group: "Darījumi",
  label,
  source: { name: "VZD", url: source },
  caveat:
    "Reģistrēti pirkuma darījumi; summa attiecas uz visu darījumu, arī ja tajā ir vairāki objekti vai domājamās daļas.",
  run: async (point, signal) => {
    const near = await propertyLayer(
      kind,
      bboxAround(point.lng, point.lat, 35),
      22,
      50,
      signal,
    );
    const items = parseTransactions(near.features);
    if (!items.length) {
      const wide = await propertyLayer(
        kind,
        bboxAround(point.lng, point.lat, 300),
        17,
        1,
        signal,
      );
      return wide.total
        ? {
            status: "clear" as const,
            summary: `Šajā ēkā nav; apkārtnē (300 m) — ${new Intl.NumberFormat("lv-LV").format(wide.total)}`,
            items: [],
            severity: 0 as const,
          }
        : clear("Ēkā un apkārtnē nav reģistrētu darījumu");
    }
    return found(
      summariseTransactions(items),
      items.slice(0, 6).map((t) => ({
        id: t.id,
        title: `Darījums ${formatDate(t.date)}`,
        facts: [
          {
            label: "Summa",
            value: t.amount
              ? `${new Intl.NumberFormat("lv-LV").format(t.amount)} €`
              : "nav norādīta",
          },
        ],
      })),
      0,
      items.length > 6,
    );
  },
});

const construction = (
  kind: "newBuildings" | "reconstruction" | "demolition",
  label: string,
  severity: Check["severity"],
): Definition => ({
  id: kind,
  group: "Būvniecība",
  label,
  source: {
    name: "BIS / BVKB",
    url: "https://data.gov.lv/dati/dataset/bis_04lylzfvt9f25h4divvcfq",
  },
  caveat:
    "Būvniecības lietas; dati neapliecina pašreiz notiekošus būvdarbus. Vecākas lietas nav pierādījums par pašreizējiem darbiem.",
  run: async (point, signal) => {
    const near = await propertyLayer(
      kind,
      bboxAround(point.lng, point.lat, 60),
      22,
      6,
      signal,
    );
    const items = (near.features ?? [])
      .map((feature) => {
        const p = (feature as { properties?: Record<string, unknown> })
          .properties;
        if (!p || p.cluster || p.aggregate) return null;
        return {
          id: String(p.id ?? p.caseNumber ?? ""),
          title: String(p.title || "Būvniecības lieta"),
          facts: [
            ["BIS lieta", p.caseNumber],
            ["Adrese", p.address],
            ["Būvniecības veids", p.constructionType],
          ].flatMap(([l, v]) =>
            v ? [{ label: String(l), value: String(v) }] : [],
          ),
        };
      })
      .filter((item): item is CheckItem => !!item?.id);
    if (items.length)
      return found(
        `${items.length} ${items.length === 1 ? "lieta" : "lietas"} līdz 60 m`,
        items,
        severity,
      );
    const wide = await propertyLayer(
      kind,
      bboxAround(point.lng, point.lat, 250),
      17,
      1,
      signal,
    );
    return wide.total
      ? {
          status: "clear",
          summary: `Šajā punktā nav; ${new Intl.NumberFormat("lv-LV").format(wide.total)} apkārtnē (250 m)`,
          items: [],
          severity: 0,
        }
      : clear("Līdz 250 m nav lietu");
  },
});

export const CHECKS: Definition[] = [
  planning("zoning", "Funkcionālais zonējums", 1, (items) => {
    const first = items[0];
    const code = fact(first, "Apzīmējums") ?? fact(first, "Kods");
    return code ? `Zonējums ${code}` : "Funkcionālais zonējums noteikts";
  }),
  planning(
    "localPlans",
    "Lokālplānojums",
    1,
    () => "Ietilpst spēkā esošā lokālplānojuma teritorijā",
  ),
  planning(
    "detailedPlans",
    "Detālplānojums",
    1,
    () => "Ietilpst spēkā esošā detālplānojuma teritorijā",
  ),
  planning(
    "restrictions",
    "Apgrūtinātās teritorijas",
    2,
    (items) =>
      `${items.length === 1 ? "1 apgrūtinājums" : `${items.length}+ apgrūtinājumi`} plānošanas dokumentos`,
  ),
  planning(
    "specialConditions",
    "Teritorijas ar īpašiem noteikumiem",
    2,
    () => "Atrodas teritorijā ar īpašiem noteikumiem (TIN)",
  ),
  planning(
    "riskZones",
    "Plānošanas riska teritorijas",
    2,
    () => "Atrodas plānošanas dokumentos norādītā riska teritorijā",
  ),
  flood("floodSea", "Jūras plūdi 1%"),
  flood("floodSpring", "Pavasara plūdi 1%"),
  flood("floodIce", "Ledus plūdi 1%"),
  noise("noiseRiga", "Troksnis Rīgā (diennaktī)", "day"),
  noise("noiseRigaNight", "Troksnis Rīgā (naktī)", "night"),
  noise("noiseRail", "Dzelzceļa troksnis", "day"),
  noise("noiseAirport", "Lidostas troksnis", "day"),
  environmentPoint(
    "pollutionHistorical",
    "Piesārņotās vietas",
    "Piesārņota vai potenciāli piesārņota vieta līdz 50 m",
    2,
  ),
  environmentPoint(
    "degradedBuildings",
    "Degradētas būves",
    "Degradēta būve šajā vietā",
    2,
  ),
  nature(
    "protectedAreas",
    "Aizsargājamās teritorijas",
    "Atrodas īpaši aizsargājamā dabas teritorijā",
    3,
  ),
  nature(
    "natureMonuments",
    "Dabas pieminekļi",
    "Dabas piemineklis šajā vietā",
    2,
  ),
  nature(
    "notableTrees",
    "Dižkoki un vērtīgie koki",
    "Reģistrēts vērtīgs koks tuvumā",
    1,
  ),
  nature(
    "forestStands",
    "Meža nogabali",
    "Meža zeme pēc VMD inventarizācijas",
    1,
  ),
  construction("newBuildings", "Jaunbūves", 1),
  construction("reconstruction", "Pārbūves", 1),
  construction("demolition", "Nojaukšana", 2),
  transactions(
    "apartmentTransactions",
    "Dzīvokļu darījumi",
    "https://data.gov.lv/dati/dataset/darijumi-ar-telpu-grupam",
  ),
  transactions(
    "houseTransactions",
    "Zemes un ēku darījumi",
    "https://data.gov.lv/dati/dataset/darijumi-ar-zemes-vienibam-un-buvem",
  ),
  transactions(
    "landTransactions",
    "Zemes darījumi",
    "https://data.gov.lv/dati/dataset/darijumi-ar-zemes-vienibam",
  ),
];

/** The map services answer a few requests at once; more and they return 503. */
async function pool<T>(
  jobs: (() => Promise<T>)[],
  concurrency: number,
  signal: AbortSignal,
) {
  let next = 0;
  await Promise.all(
    Array.from({ length: concurrency }, async () => {
      while (!signal.aborted) {
        const index = next++;
        if (index >= jobs.length) return;
        await jobs[index]();
      }
    }),
  );
}

async function withRetry<T>(run: () => Promise<T>, signal: AbortSignal) {
  try {
    return await run();
  } catch (error) {
    if (signal.aborted) throw error;
    await new Promise((resolve) => setTimeout(resolve, 600));
    return run();
  }
}

/**
 * Runs every point check and reports after each one, so the panel fills in as
 * answers arrive. Failed sources are reported as unavailable, never as "clear".
 */
export async function analysePlace(
  point: PlacePoint,
  signal: AbortSignal,
  onUpdate: (analysis: PlaceAnalysis) => void,
) {
  const state: PlaceAnalysis = {
    point,
    parcel: null,
    building: null,
    energy: null,
    checks: [],
    signals: [],
    coverage: coverage([]),
    pending: CHECKS.length + 3,
    finished: false,
  };
  const publish = () => {
    if (signal.aborted) return;
    state.checks = [...state.checks];
    state.signals = buildSignals(state.checks);
    state.coverage = coverage(state.checks);
    onUpdate({ ...state });
  };
  const done = () => {
    state.pending -= 1;
    state.finished = state.pending <= 0;
    publish();
  };

  const cadastre = async () => {
    const [parcel, building] = await Promise.allSettled([
      inspectCadastre("parcels", point.lng, point.lat, signal),
      inspectCadastre("buildings", point.lng, point.lat, signal),
    ]);
    if (parcel.status === "fulfilled" && parcel.value) {
      const area = Number(parcel.value.areavalue);
      state.parcel = {
        reference: String(parcel.value.nationalcadastralreference ?? ""),
        area: Number.isFinite(area) ? area : null,
      };
    }
    if (building.status === "fulfilled" && building.value) {
      state.building = {
        reference: String(building.value.inspireid ?? ""),
        facts: buildingFacts(building.value),
      };
    }
    done();
    if (state.building?.reference) {
      try {
        const response = await fetch(
          `/api/v1/map/property-layers/building-energy/${encodeURIComponent(state.building.reference)}`,
          { signal },
        );
        if (response.ok) {
          const body = await response.json();
          const latest = Array.isArray(body.items) ? body.items[0] : null;
          if (latest?.energyClass)
            state.energy = {
              class: String(latest.energyClass),
              issued: String(latest.issuedAt ?? ""),
              valid: latest.validity === "current",
            };
        }
      } catch {
        /* optional enrichment */
      }
    }
    done();
  };

  const jobs: (() => Promise<void>)[] = [
    cadastre,
    ...CHECKS.map((definition) => async () => {
      let result: Result;
      try {
        result = await withRetry(() => definition.run(point, signal), signal);
      } catch (error) {
        if (signal.aborted) return;
        result = {
          status: "unavailable",
          summary: "Avots pašlaik nav pieejams",
          items: [],
          severity: 0,
        };
        void error;
      }
      state.checks.push({
        id: definition.id,
        group: definition.group,
        label: definition.label,
        source: definition.source,
        caveat: definition.caveat,
        ...result,
      });
      done();
    }),
  ];
  // The cadastre job reports twice (facts, then the optional certificate).
  state.pending = CHECKS.length + 2;
  await pool(jobs, 4, signal);
  if (!signal.aborted) {
    state.pending = 0;
    state.finished = true;
    publish();
  }
}
