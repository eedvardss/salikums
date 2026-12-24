/** Next 16 may keep path segments escaped in params; null when they cannot be read. */
export function decodeSegment(segment: string) {
  try {
    return decodeURIComponent(segment);
  } catch {
    return null;
  }
}

/** The search a person or professional page was opened from, for its way back. */
export const searchQueryParam = (q: string | string[] | undefined) =>
  typeof q === "string" ? q.slice(0, 200) : "";

/** A company registration number from the address, or an empty text. */
export const companyParam = (company: string | string[] | undefined) =>
  typeof company === "string" && /^[0-9]{11}$/.test(company) ? company : "";
