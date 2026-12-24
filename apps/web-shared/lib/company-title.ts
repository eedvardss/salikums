/** Splits the legal form out of a company's registered title for compact rows. */
const prefixes: [RegExp, string][] = [
  [/^Sabiedrība ar ierobežotu atbildību\s+/i, "SIA"],
  [/^Akciju sabiedrība\s+/i, "AS"],
  [/^Individuālais komersants\s+/i, "IK"],
  [/^Zemnieku saimniecība\s+/i, "ZS"],
  [/^Zvejnieku saimniecība\s+/i, "ZvS"],
  [/^(SIA|AS|IK|ZS)\s+/, "$1"],
];
const suffix = /\s+(SIA|AS|IK|ZS)$/;
const quoted = /^["„“”«'](.+?)["“”»']$/;

export function splitCompanyTitle(title: string): {
  name: string;
  form: string | null;
} {
  let name = title.trim();
  let form: string | null = null;
  for (const [pattern, label] of prefixes) {
    const match = name.match(pattern);
    if (match) {
      form = label === "$1" ? match[1] : label;
      name = name.slice(match[0].length);
      break;
    }
  }
  if (!form) {
    const match = name.match(suffix);
    if (match) {
      form = match[1];
      name = name.slice(0, -match[0].length);
    }
  }
  const inner = name.trim().match(quoted);
  if (inner) name = inner[1];
  name = name.trim();
  return name ? { name, form } : { name: title.trim(), form: null };
}

/** The quoted part of a registered title, or the whole title without one. */
export const companyShortName = (title: string) =>
  title.match(/[“"]([^”"]+)[”"]/)?.[1] || title;

/**
 * Legal forms whose holder is a natural person (Komerclikums: an individual
 * merchant is a natural person). Their profiles are person-like pages, so they
 * are kept out of search-engine indexes like person profiles.
 */
const naturalPersonForms = new Set([
  "individuālais komersants",
  "individuālais uzņēmums",
]);

export function isNaturalPersonForm(legalForm: string | null | undefined) {
  return naturalPersonForms.has((legalForm ?? "").trim().toLowerCase());
}
