/**
 * Display-only enrichment of the verified VZD WMS GetFeatureInfo fields.
 * Do not pass WFS's nested INSPIRE objects to this parser or infer ownership,
 * legal property composition, or an address relation from these attributes.
 *
 * Code definitions: https://inspire-mif.github.io/technical-guidelines/data/bu/dataspecification_bu.html
 * https://eur-lex.europa.eu/eli/reg/2013/1253/oj/eng (Buildings, 2.3.3.2–3).
 * Latvian labels below are display translations, not additional source facts.
 */
const USE_LABELS: Readonly<Record<string, string>> = {
  residential: "Dzīvojamā ēka",
  individualResidence: "Viena mājokļa ēka",
  collectiveResidence: "Vairāku mājokļu ēka",
  twoDwellings: "Divu mājokļu ēka",
  moreThanTwoDwellings: "Daudzdzīvokļu ēka",
  residenceForCommunities: "Kolektīvās dzīvošanas ēka",
  agriculture: "Lauksaimniecība",
  industrial: "Rūpniecība",
  commerceAndServices: "Tirdzniecība un pakalpojumi",
  office: "Biroji",
  trade: "Tirdzniecība",
  publicServices: "Sabiedriskie pakalpojumi",
  ancillary: "Palīgēka",
};

const CONDITION_LABELS: Readonly<Record<string, string>> = {
  declined: "Nav izmantojama normālos apstākļos",
  demolished: "Nojaukta",
  // Functional does not certify legal commissioning or current occupancy.
  functional: "Funkcionē",
  projected: "Tiek projektēta",
  ruin: "Drupas",
  underConstruction: "Tiek būvēta",
};

function codeLabel(
  value: unknown,
  list: string,
  labels: Readonly<Record<string, string>>,
): string | null {
  if (typeof value !== "string" || !value.trim()) return null;
  const raw = value.trim();
  // Accept only the matching official list, not an arbitrary URL's last segment.
  const prefix = new RegExp(
    `^https?://inspire\\.ec\\.europa\\.eu/codelist/${list}/([A-Za-z]+)/*$`,
  );
  const code = raw.match(prefix)?.[1] ?? raw;
  return Object.hasOwn(labels, code) ? labels[code] : `Avota kods: ${raw}`;
}

export function buildingUseLabel(value: unknown): string | null {
  return codeLabel(value, "CurrentUseValue", USE_LABELS);
}

export function buildingConditionLabel(value: unknown): string | null {
  return codeLabel(value, "ConditionOfConstructionValue", CONDITION_LABELS);
}

function nonnegativeNumber(value: unknown): number | null {
  if (typeof value !== "number" && typeof value !== "string") return null;
  if (typeof value === "string" && !/^\d+(?:\.\d+)?$/.test(value.trim()))
    return null;
  const number = Number(value);
  return Number.isFinite(number) && number >= 0 ? number : null;
}

export type BuildingFact = { label: string; value: string };

function constructionYear(value: unknown): string | null {
  if (typeof value !== "string" && typeof value !== "number") return null;
  const raw = String(value).trim();
  const match = raw.match(
    /^(\d{4})(?:-(\d{2})(?:-(\d{2})(?:T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?)?)?)?$/,
  );
  if (!match || Number(match[1]) === 0) return null;
  const year = Number(match[1]);
  const month = match[2] ? Number(match[2]) : 1;
  const day = match[3] ? Number(match[3]) : 1;
  const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
  const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  if (month < 1 || month > 12 || day < 1 || day > days[month - 1]) return null;
  if (raw.includes("T") && !Number.isFinite(Date.parse(raw))) return null;
  // Display only the source year; timestamps do not prove day-level precision.
  return match[1];
}

/** Facts for the building panel; missing/invalid facts are omitted. */
export function buildingFacts(
  properties: Record<string, unknown>,
): BuildingFact[] {
  const facts: BuildingFact[] = [];
  const use = buildingUseLabel(properties.currentuse);
  const condition = buildingConditionLabel(properties.conditionofconstr);
  if (use) facts.push({ label: "Lietojums", value: use });
  if (condition) facts.push({ label: "Stāvoklis", value: condition });

  // INSPIRE building units are not necessarily dwellings or legal properties.
  for (const [field, label] of [
    ["numberoffloorsaboveground", "Virszemes stāvi"],
    ["numberofdwellings", "Dzīvokļi"],
    ["numberofbuildingunits", "Ēkas vienības (INSPIRE)"],
  ]) {
    const count = nonnegativeNumber(properties[field]);
    if (count !== null && Number.isSafeInteger(count))
      facts.push({ label, value: String(count) });
  }

  const year = constructionYear(properties.dateofconstruction);
  if (year) facts.push({ label: "Būvniecības gads", value: year });

  const height = nonnegativeNumber(properties.heightaboveground);
  const unit = properties.heightaboveground_uom;
  const knownMetres =
    unit === "m" ||
    unit === "urn:ogc:def:uom:OGC::m" ||
    unit === "http://www.opengis.net/def/uom/OGC/1.0/metre";
  // Never assume the height unit from the map CRS, and never turn null into 0.
  if (height !== null && knownMetres)
    facts.push({
      label: "Augstums virs zemes",
      value: `${new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 3 }).format(height)} m`,
    });
  return facts;
}
