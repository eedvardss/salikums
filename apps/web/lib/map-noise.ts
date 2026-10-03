/** One Riga contour at a time: source and indicator are independent choices. */
export const NOISE_PERIODS = [
  { id: "day", label: "Diennakts", indicator: "Lden" },
  { id: "night", label: "Nakts", indicator: "Lnight" },
] as const;
export type NoisePeriod = (typeof NOISE_PERIODS)[number]["id"];

export const RIGA_NOISE_SOURCES = [
  { id: "all", label: "Visi avoti" },
  { id: "roads", label: "Autoceļi" },
  { id: "rail", label: "Dzelzceļš" },
  { id: "airport", label: "Lidosta" },
  { id: "industry", label: "Rūpniecība" },
] as const;
export type RigaNoiseSource = (typeof RIGA_NOISE_SOURCES)[number]["id"];

const LAYERS = {
  all: { day: "noiseRiga", night: "noiseRigaNight" },
  roads: { day: "noiseRigaRoad", night: "noiseRigaRoadNight" },
  rail: { day: "noiseRigaRail", night: "noiseRigaRailNight" },
  airport: { day: "noiseRigaAirport", night: "noiseRigaAirportNight" },
  industry: { day: "noiseRigaIndustry", night: "noiseRigaIndustryNight" },
} as const;
export type RigaNoiseKind = (typeof LAYERS)[RigaNoiseSource][NoisePeriod];
export const RIGA_NOISE_KINDS = Object.values(LAYERS).flatMap((layer) => [
  layer.day,
  layer.night,
]);
export const RIGA_NOISE_COVERAGE_NOTE =
  "Rīgas aglomerācija · 2021. gada modelis, dB. Ārpus iekrāsotās teritorijas trokšņa līmenis nav noteikts.";

export function rigaNoiseLayer(
  source: RigaNoiseSource,
  period: NoisePeriod,
): RigaNoiseKind {
  return LAYERS[source][period];
}

export function rigaNoiseSelection(
  layers: Readonly<Partial<Record<string, boolean>>>,
) {
  for (const { id: source } of RIGA_NOISE_SOURCES) {
    for (const { id: period } of NOISE_PERIODS) {
      if (layers[rigaNoiseLayer(source, period)])
        return { enabled: true, source, period };
    }
  }
  return {
    enabled: false,
    source: "all" as RigaNoiseSource,
    period: "day" as NoisePeriod,
  };
}

/** Changing a source/period clears competing Riga contours, never other overlays. */
export function selectRigaNoise<T extends Partial<Record<string, boolean>>>(
  layers: T,
  source: RigaNoiseSource,
  period: NoisePeriod,
  enabled = true,
): T & Record<RigaNoiseKind, boolean> {
  const next = { ...layers } as T & Record<RigaNoiseKind, boolean>;
  for (const kind of RIGA_NOISE_KINDS) next[kind] = false;
  next[rigaNoiseLayer(source, period)] = enabled;
  return next;
}
