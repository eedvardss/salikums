export type FellingStatus = "reached" | "depends" | "not" | null;

export type ForestSpecies = {
  code: string;
  name: string;
  age: number;
  height: number;
  diameter: number;
  basalArea: number;
  share: number | null;
};
export type ForestStand = {
  id: string;
  block: string;
  stand: string;
  areaHa: number | null;
  forestHa: number | null;
  category: string;
  isStand: boolean;
  origin: string | null;
  inventoryYear: number | null;
  restriction: string | null;
  plantation: boolean;
  species?: ForestSpecies[];
  mainSpecies?: string;
  ageNow?: number;
  m3PerHa?: number;
  m3Total?: number;
  fellingStatus?: FellingStatus;
  fellingAge?: { from: number; to: number } | null;
};
export type ForestParcel = {
  reference: string;
  covered: boolean;
  recordCount: number;
  stands: ForestStand[];
  inventoryYears: number[];
  summary?: {
    standCount: number;
    areaHa: number;
    forestHa: number;
    m3Total: number;
    species: { name: string; share: number }[];
    ageClasses: { label: string; ha: number }[];
    readyHa: number;
    dependsHa: number;
    otherLand: { name: string; ha: number }[];
  };
  source: {
    name: string;
    url: string;
    licence: string;
    updated: string | null;
    law: { name: string; url: string };
    regulation: { name: string; url: string };
  };
  note: string;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new Error("Invalid forest response");
  return value as Record<string, unknown>;
}

/** Light structural check; the API is first-party and its numbers are trusted. */
export function parseForestParcel(
  value: unknown,
  reference: string,
): ForestParcel {
  const body = object(value);
  if (
    body.reference !== reference ||
    !Array.isArray(body.stands) ||
    body.stands.length > 200 ||
    (body.covered && !object(body.summary)) ||
    !object(body.source)
  )
    throw new Error("Invalid forest identity");
  return body as unknown as ForestParcel;
}

/** One line on the felling-age comparison, e.g. "Cirtes vecums sasniegts (≥ 81 g.)". */
export function fellingText(stand: ForestStand) {
  const range = stand.fellingAge;
  if (!stand.fellingStatus || !range)
    return "Cirtes vecums šai sugai nav noteikts";
  const years =
    range.from === range.to ? `${range.from}` : `${range.from}–${range.to}`;
  return {
    reached: `Cirtes vecums sasniegts (≥ ${range.to} g.)`,
    depends: `Cirtes vecums atkarīgs no bonitātes (${years} g.)`,
    not: `Cirtes vecums nav sasniegts (no ${range.from} g.)`,
  }[stand.fellingStatus];
}

export function standLabel(stand: ForestStand) {
  return `${stand.block}. kv., ${stand.stand}. nog.`;
}
