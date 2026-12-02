/**
 * Fetches a company's relationship network. One request per URL is shared for
 * five minutes so switching presentation or collapsing a loaded level reuses
 * source data instead of refetching it.
 */
import type { Network } from "./types";

const CACHE_MS = 300000;
const CACHE_SIZE = 24;
const sourceCache = new Map<
  string,
  { at: number; request: Promise<Network> }
>();

export function relationshipsUrl(companyId: string, depth: number) {
  return `/api/v1/companies/${companyId}/relationships?depth=${depth}`;
}

export function fetchNetwork(url: string) {
  const cached = sourceCache.get(url);
  if (cached && Date.now() - cached.at < CACHE_MS) return cached.request;
  const request: Promise<Network> = fetch(url)
    .then((r) => {
      if (!r.ok) throw new Error("Neizdevās ielādēt grafiku.");
      return r.json() as Promise<Network>;
    })
    .catch((error) => {
      // A newer request for the URL may have replaced this one.
      if (sourceCache.get(url)?.request === request) sourceCache.delete(url);
      throw error;
    });
  // Replacing an expired entry for this URL never evicts another URL's entry.
  sourceCache.delete(url);
  if (sourceCache.size >= CACHE_SIZE)
    sourceCache.delete(sourceCache.keys().next().value!);
  sourceCache.set(url, { at: Date.now(), request });
  return request;
}
