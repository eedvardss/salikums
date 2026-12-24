import type { CadastralFacts } from "./map-cadastral-profile";
import type { MarketKind } from "./map-market";
import { buildingFacts } from "./map-property";

const FLOORS = "Virszemes stāvi";
const YEAR = "Būvniecības gads";
const USE = "Lietojums";
/** Facts the property header shows. */
const HEADER_FACTS = [FLOORS, YEAR, USE];

/**
 * A building's header facts, plus the rest for the details section. The cadastral
 * text data win; the INSPIRE map facts fill in what they leave out.
 */
export function buildingSummary(
  official: CadastralFacts | undefined,
  mapFacts: Record<string, unknown> | null,
) {
  const facts = mapFacts ? buildingFacts(mapFacts) : [];
  const mapFact = (label: string) =>
    facts.find((fact) => fact.label === label)?.value;
  return {
    floors: official?.floors ?? mapFact(FLOORS),
    year: official?.useStartYear ?? mapFact(YEAR),
    use: official?.use ?? mapFact(USE),
    otherFacts: facts.filter((fact) => !HEADER_FACTS.includes(fact.label)),
  };
}

/** The kind of nearby sales comparable to this object; null when there is none. */
export function marketKind(
  isBuilding: boolean,
  official: CadastralFacts | undefined,
): MarketKind | null {
  if (!isBuilding) return "land";
  if (official?.useCode === "1110") return "house";
  if (official?.useCode === "1122") return "apartment";
  return null;
}

/** The land-use code when the whole parcel has a single one. */
export function singlePurposeCode(official: CadastralFacts | undefined) {
  const purposes = official?.purposes ?? [];
  return new Set(purposes.map((purpose) => purpose.code)).size === 1
    ? purposes[0].code
    : "";
}
