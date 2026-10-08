import { number, plural } from "./format.ts";

/** The API's row cap; `/api/v1/discovery/options` reports the live value. */
export const DEFAULT_EXPORT_LIMIT = 50000;

export const companies = (count: number) =>
  `${number(count)} ${plural(count, "uzņēmums", "uzņēmumi")}`;

/**
 * The CSV request for one applied `/companies` selection: the same filters and
 * sort, without the list's own paging, so the whole result set is exported.
 */
export function exportPath(query: string) {
  const next = new URLSearchParams(query);
  next.delete("offset");
  next.delete("limit");
  const search = next.toString();
  return "/api/v1/discovery.csv" + (search ? "?" + search : "");
}

/** "1 200 no 43 911 uzņēmumiem" — rows received out of the selection. */
export const exportProgress = (rows: number, total: number) =>
  `${number(rows)} no ${number(total)} ${plural(total, "uzņēmuma", "uzņēmumiem")}`;

/** Why the selection cannot be exported right now, or "" when it can. */
export function exportBlock(
  total: number | null | undefined,
  limit = DEFAULT_EXPORT_LIMIT,
) {
  if (total == null) return "Uzgaidi, kamēr atlase ielādējas.";
  if (total === 0) return "Atlasē nav uzņēmumu, ko lejupielādēt.";
  if (total > limit)
    return `CSV var lejupielādēt līdz ${number(limit)} uzņēmumiem, bet atlasē ir ${companies(total)}. Sašaurini filtrus.`;
  return "";
}

/** The attachment filename the API chose, restricted to safe characters. */
export function attachmentName(
  disposition: string | null,
  fallback = "uznemumu-atlase.csv",
) {
  const name = /filename="([^"]+)"/.exec(disposition || "")?.[1] || "";
  return /^[\w.-]+\.csv$/.test(name) ? name : fallback;
}

/** Line feeds in a received chunk; the header is one line, each company one more. */
export function lineFeeds(chunk: Uint8Array) {
  let count = 0;
  for (const byte of chunk) if (byte === 10) count += 1;
  return count;
}

/** A user-facing message from a failed export response body. */
export function exportError(status: number, body: unknown) {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string" && detail) return detail;
  return status === 422
    ? "Pārbaudi ievadītos filtrus un diapazonus."
    : "Neizdevās sagatavot CSV. Mēģini vēlreiz.";
}
