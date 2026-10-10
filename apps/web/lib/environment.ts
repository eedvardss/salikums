/**
 * Company "Vide" tab: VVD permits and EU ETS / E-PRTR installations. The API owns
 * matching (exact registration number, permit number or unique exact name) and order;
 * this module only words statuses, dates, units and match methods.
 */
import { date, number } from "./format.ts";

export type PermitDetail = {
  label: string;
  value: string | number;
  type: "text" | "date" | "number";
};

export type PermitItem = {
  kind: string;
  code: string | null;
  label: string | null;
  category: string | null;
  details: PermitDetail[];
};

export type Permit = {
  id: string;
  source: string;
  family: string;
  kind: "permit" | "licence" | "registration";
  record_number: string;
  category: string | null;
  status: string;
  status_label: string | null;
  issued_on: string | null;
  valid_from: string | null;
  valid_until: string | null;
  term_label: string | null;
  suspended_on: string | null;
  cancelled_on: string | null;
  operator_name: string | null;
  installation_name: string | null;
  site_address: string | null;
  activity: string | null;
  issuer: string | null;
  register_url: string | null;
  latitude: number | null;
  longitude: number | null;
  details: PermitDetail[];
  items: PermitItem[];
};

export type EmissionPoint = {
  year: number;
  medium: "ets" | "air" | "water" | "waste";
  metric: string;
  substance: string;
  qualifier: string;
  value: number;
  unit: string;
};

export type Installation = {
  id: string;
  source: string;
  sources: string[];
  kind: "ets_stationary" | "ets_aircraft" | "ets_maritime" | "eprtr_facility";
  source_ref: string;
  name: string | null;
  holder_name: string | null;
  sector: string | null;
  activity_code: string | null;
  site: string | null;
  latitude: number | null;
  longitude: number | null;
  permit_number: string | null;
  permit_status: string | null;
  permit_ended_on: string | null;
  first_year: number | null;
  last_year: number | null;
  match_method: string | null;
  match_evidence: string | null;
  emissions: {
    series: EmissionPoint[];
    releases: EmissionPoint[];
    transfers: EmissionPoint[];
  };
};

export type EnvironmentSource = {
  key: string;
  family: string;
  title: string;
  publisher: string;
  dataset_url: string;
  resource_url: string;
  licence_id: string;
  source_modified_at: string | null;
  acquired_at: string;
  row_count: number;
  labels: Record<string, string | null>;
};

export type CompanyEnvironment = {
  available: boolean;
  registration_number: string;
  permits: { total: number; current: number; items: Permit[] };
  installations: Installation[];
  sources: EnvironmentSource[];
  notes: string[];
};

/** Status codes whose published label is only supported by a green tone. */
export const currentStatuses = ["active", "partly_suspended", "registered"];

/** A permit is in force when its status says so and no end date has passed. */
export function isCurrent(permit: Permit, today = new Date()) {
  const now = today.toISOString().slice(0, 10);
  return (
    currentStatuses.includes(permit.status) &&
    (!permit.valid_until || permit.valid_until >= now) &&
    (!permit.cancelled_on || permit.cancelled_on > now)
  );
}

export function statusTone(permit: Permit, today = new Date()) {
  if (!isCurrent(permit, today)) return "ended";
  return permit.status === "active" || permit.status === "registered"
    ? "current"
    : "paused";
}

const kindNames = {
  permit: "Atļauja",
  licence: "Licence",
  registration: "Reģistrācija",
} as const;
export const kindLabel = (kind: Permit["kind"]) => kindNames[kind];

/** Published status wording, with a note when the end date has already passed. */
export function statusText(permit: Permit, today = new Date()) {
  const label = permit.status_label || "";
  const expired =
    currentStatuses.includes(permit.status) && !isCurrent(permit, today);
  return expired ? `${label ? label + ", " : ""}termiņš beidzies` : label;
}

/** [label, value] rows in source wording; empty values are left out. */
export function permitFacts(permit: Permit, source?: EnvironmentSource) {
  const labels = source?.labels || {};
  const dates: [keyof Permit, string][] = [
    ["issued_on", "Izsniegta"],
    ["valid_from", "Derīga no"],
    ["valid_until", "Derīga līdz"],
    ["suspended_on", "Apturēta"],
    ["cancelled_on", "Atcelta"],
  ];
  const facts: [string, string][] = [];
  for (const [field, fallback] of dates) {
    const value = permit[field];
    if (typeof value === "string" && value)
      facts.push([labels[field] || fallback, date(value)]);
  }
  if (permit.term_label && !permit.valid_until)
    facts.push([labels.valid_until || "Derīguma termiņš", permit.term_label]);
  if (permit.issuer) facts.push(["Izsniedzējs", permit.issuer]);
  for (const detail of permit.details)
    facts.push([
      detail.label,
      detail.type === "date"
        ? date(String(detail.value))
        : detail.type === "number"
          ? number(Number(detail.value), 2)
          : String(detail.value),
    ]);
  return facts;
}

/** Where the permit applies: installation and site as published. */
export const permitPlace = (permit: Permit) =>
  [permit.installation_name, permit.site_address]
    .filter((part, index, all) => part && all.indexOf(part) === index)
    .join(" · ");

/** The permit's child activities as short lines; the first few are shown inline. */
export function activityLines(permit: Permit) {
  const lines = permit.items
    .filter((item) => item.label)
    .map((item) => {
      const head = [item.code, item.category && `(${item.category})`]
        .filter(Boolean)
        .join(" ");
      return head ? `${head} ${item.label}` : String(item.label);
    });
  if (!lines.length && permit.activity) lines.push(permit.activity);
  return lines;
}

export const matchLabels: Record<string, string> = {
  registry_number: "reģistrācijas numurs avotā",
  permit_number: "atļaujas numurs",
  permit_site_name: "atļaujas darbības vieta un nosaukums",
  exact_name: "precīzs nosaukums",
};
export const matchLabel = (method: string | null) =>
  (method && matchLabels[method]) || "";

export const installationKinds: Record<Installation["kind"], string> = {
  ets_stationary: "ES ETS stacionārā iekārta",
  ets_aircraft: "ES ETS gaisa kuģu operators",
  ets_maritime: "ES ETS kuģniecības uzņēmums",
  eprtr_facility: "E-PRTR objekts",
};

const sectors: Record<string, string> = {
  "Combustion installations with a rated thermal input exceeding 20 MW":
    "Kurināmā sadedzināšana (virs 20 MW)",
  "Combustion of fuels": "Kurināmā sadedzināšana",
  "Aircraft operator": "Aviācija",
  "Maritime operator holding": "Kuģniecība",
  "Installations for the manufacture of glass including glass fibre":
    "Stikla un stikla šķiedras ražošana",
  "Manufacture of ceramics": "Keramikas ražošana",
  "Production of cement clinker": "Cementa klinkera ražošana",
  "Production of pig iron or steel": "Čuguna vai tērauda ražošana",
  "Production of paper or cardboard": "Papīra vai kartona ražošana",
  "Production or processing of gypsum or plasterboard":
    "Ģipša izstrādājumu ražošana",
  "Capture of greenhouse gases under Directive 2009/31/EC":
    "Siltumnīcefekta gāzu uztveršana",
  "Other activity opted-in pursuant to Article 24 of Directive 2003/87/EC":
    "Cita darbība (brīvprātīgi iekļauta)",
  "Energy sector": "Enerģētika",
  "Chemical industry": "Ķīmiskā rūpniecība",
  "Mineral industry": "Minerālu rūpniecība",
  "Production and processing of metals": "Metālu ražošana un apstrāde",
  "Paper and wood production and processing":
    "Papīra un koksnes ražošana un apstrāde",
  "Intensive livestock production and aquaculture":
    "Intensīva lopkopība un akvakultūra",
  "Waste and wastewater management": "Atkritumu un notekūdeņu apsaimniekošana",
  "Animal and vegetable products from the food and beverage sector":
    "Dzīvnieku un augu izcelsmes pārtikas produkti",
  "Other activities": "Citas darbības",
};
export const sectorLabel = (sector: string | null) =>
  sector ? sectors[sector] || sector : "";

const substances: Record<string, string> = {
  "Ammonia (NH3)": "Amonjaks (NH₃)",
  "Nitrogen oxides (NOX)": "Slāpekļa oksīdi (NOx)",
  "Carbon dioxide (CO2)": "Oglekļa dioksīds (CO₂)",
  "Carbon dioxide (CO2) excluding biomass": "CO₂ bez biomasas",
  "Particulate matter (PM10)": "Daļiņas PM10",
  "Fine particulate matter (PM2.5)": "Daļiņas PM2,5",
  "Nitrous oxide (N2O)": "Dislāpekļa oksīds (N₂O)",
  "Methane (CH4)": "Metāns (CH₄)",
  "Carbon monoxide (CO)": "Oglekļa monoksīds (CO)",
  "Sulphur oxides (SOX)": "Sēra oksīdi (SOx)",
  "Non-methane volatile organic compounds (NMVOC)":
    "Gaistošie organiskie savienojumi (bez metāna)",
  "Mercury and compounds (as Hg)": "Dzīvsudrabs un savienojumi (Hg)",
  "Cadmium and compounds (as Cd)": "Kadmijs un savienojumi (Cd)",
  "Nickel and compounds (as Ni)": "Niķelis un savienojumi (Ni)",
  "Zinc and compounds (as Zn)": "Cinks un savienojumi (Zn)",
  "Copper and compounds (as Cu)": "Varš un savienojumi (Cu)",
  "Lead and compounds (as Pb)": "Svins un savienojumi (Pb)",
  "Chromium and compounds (as Cr)": "Hroms un savienojumi (Cr)",
  "Arsenic and compounds (as As)": "Arsēns un savienojumi (As)",
  "Total nitrogen": "Kopējais slāpeklis",
  "Total phosphorus": "Kopējais fosfors",
  "Total organic carbon(as total C or COD/3) (TOC)":
    "Kopējais organiskais ogleklis",
  "Phenols (as total C)": "Fenoli",
  Benzene: "Benzols",
  Naphthalene: "Naftalīns",
  Trichloromethane: "Trihlormetāns",
  "Dichloromethane (DCM)": "Dihlormetāns",
  "Polycyclic aromatic hydrocarbons (PAHs)":
    "Policikliskie aromātiskie ogļūdeņraži",
  "Hydro-fluorocarbons (HFCS)": "Hidrofluorogļūdeņraži (HFC)",
  "Fluorine and inorganic compounds (as HF)":
    "Fluors un neorganiskie savienojumi (HF)",
  "Chlorine and inorganic compounds (as HCl)":
    "Hlors un neorganiskie savienojumi (HCl)",
  "Di-(2-ethyl hexyl) phthalate (DEHP)": "Di(2-etilheksil)ftalāts (DEHP)",
};
export const substanceLabel = (substance: string) =>
  substances[substance] || substance;

/** Waste transfer wording: classification and treatment as the source codes them. */
export const wasteLabel = (point: EmissionPoint) =>
  `${point.substance === "HW" ? "Bīstamie atkritumi" : "Nebīstamie atkritumi"}, ${
    point.qualifier === "Recovery" ? "reģenerācija" : "apglabāšana"
  }`;

/** Tonnes of CO2e/CO2 with a compact scale ("1,2 milj. t", "350 tūkst. t"). */
export function tonnes(value: number) {
  const size = Math.abs(value);
  return size >= 1e6
    ? `${number(value / 1e6, 2)} milj. t`
    : size >= 1e4
      ? `${number(value / 1e3, 0)} tūkst. t`
      : `${number(value, 0)} t`;
}

/** Releases are reported in kilograms per year. */
export const kilograms = (value: number) =>
  value >= 1000
    ? tonnes(value / 1000)
    : `${number(value, value < 10 ? 1 : 0)} kg`;

export type Bar = { year: number; value: number };

/** Verified EU ETS emissions (tCO2e) per year, ascending. */
export const verifiedBars = (installation: Installation): Bar[] =>
  installation.emissions.series
    .filter((p) => p.medium === "ets" && p.metric === "verified_emissions")
    .map((p) => ({ year: p.year, value: p.value }))
    .sort((a, b) => a.year - b.year);

/** Free allocation (EUA, one allowance covers one tonne) for a given year. */
export const allocationFor = (installation: Installation, year: number) =>
  installation.emissions.series.find(
    (p) =>
      p.medium === "ets" && p.metric === "free_allocation" && p.year === year,
  )?.value ?? null;

/** E-PRTR CO2 releases (kg) as tonnes per year, for the CO2 series reported most often. */
export function co2Bars(installation: Installation): Bar[] {
  const air = installation.emissions.series.filter((p) => p.medium === "air");
  const bySubstance = new Map<string, EmissionPoint[]>();
  for (const point of air)
    bySubstance.set(point.substance, [
      ...(bySubstance.get(point.substance) || []),
      point,
    ]);
  const best = [...bySubstance.values()].sort((a, b) => b.length - a.length)[0];
  return (best || [])
    .map((p) => ({ year: p.year, value: p.value / 1000 }))
    .sort((a, b) => a.year - b.year);
}

/** Bar heights as percentages of the largest value; zero stays flat. */
export function barHeights(bars: Bar[]) {
  const top = Math.max(0, ...bars.map((b) => b.value));
  return bars.map((b) => ({
    ...b,
    height: top > 0 ? Math.max(2, Math.round((b.value / top) * 100)) : 0,
  }));
}

/** "OPEN" accounts and active permits are current; a revoked permit is stated. */
export function permitNote(installation: Installation) {
  if (installation.permit_status === "REVOKED")
    return installation.permit_ended_on
      ? `ES ETS atļauja atsaukta ${date(installation.permit_ended_on)}`
      : "ES ETS atļauja atsaukta";
  return "";
}
