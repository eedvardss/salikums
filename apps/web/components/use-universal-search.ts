import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { usePersonsPublished } from "./publication-context";

export const searchKinds = {
  companies: { label: "Uzņēmumi", placeholder: "Nosaukums vai numurs" },
  people: { label: "Cilvēki", placeholder: "Vārds un uzvārds" },
  projects: { label: "Projekti", placeholder: "Nosaukums vai numurs" },
  procurement: { label: "Līgumi", placeholder: "Līgums vai pasūtītājs" },
  addresses: { label: "Adreses", placeholder: "Iela vai adrese" },
  industries: { label: "Nozares", placeholder: "Nozare vai NACE kods" },
} as const;
export type SearchKind = keyof typeof searchKinds;
const searchKindKeys = Object.keys(searchKinds) as SearchKind[];
const companyOnlyKinds = searchKindKeys.filter((key) => key !== "people");
/** The categories on offer: no people while person data is unpublished. */
const useSearchKinds = () =>
  usePersonsPublished() ? searchKindKeys : companyOnlyKinds;

export type SearchHit = {
  id: string;
  kind: SearchKind;
  title: string;
  description: string;
  href: string;
  status?: string;
  /** Found only by name similarity: nothing contained the query (a typo). */
  similar?: boolean;
};
type SearchResults = {
  items: SearchHit[];
  total: number;
  next_offset: number | null;
  unavailable: SearchKind[];
  limited?: boolean;
};
const emptyResults: SearchResults = {
  items: [],
  total: 0,
  next_offset: null,
  unavailable: [],
};
const parseKind = (value: string | null, kinds: SearchKind[]): SearchKind =>
  value && (kinds as string[]).includes(value)
    ? (value as SearchKind)
    : "companies";
const hitKey = (hit: SearchHit) => `${hit.kind}:${hit.id}`;

/**
 * The /api/v1/search request cycle shared by both homepages: debounced
 * queries, cancellation and stale-response protection, `q`/`kind` URL state
 * and progressive pages. Rendering is left to each caller.
 */
export function useUniversalSearch({
  debounceMs,
  messages,
  onQueryChange,
}: {
  debounceMs: number;
  /** User-facing errors for a failed request and a failed later page. */
  messages: { failed: string; unavailable: string };
  /** Runs whenever a new query (or retry) starts. */
  onQueryChange?: (trimmed: string) => void;
}) {
  const params = useSearchParams();
  const kinds = useSearchKinds();
  const syncedParams = useRef(params.toString());
  const [query, setQuery] = useState(params.get("q") || "");
  const [kind, setKind] = useState<SearchKind>(
    parseKind(params.get("kind"), kinds),
  );
  const [data, setData] = useState<SearchResults>(emptyResults);
  const [busy, setBusy] = useState(false);
  const [settled, setSettled] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const pending = useRef<AbortController | null>(null);
  const currentKey = useRef("");
  const trimmed = query.trim();
  const key = `${kind}:${trimmed}`;
  currentKey.current = key;

  useEffect(() => {
    const nextParams = params.toString();
    // Restore navigation changes, but never replay our own trimmed URL into
    // the editable draft: it may already contain a space or newer keystrokes.
    if (nextParams === syncedParams.current) return;
    syncedParams.current = nextParams;
    setQuery(params.get("q") || "");
    setKind(parseKind(params.get("kind"), kinds));
  }, [params, kinds]);

  async function fetchPage(
    offset: number,
    controller: AbortController,
    requestedKey: string,
  ) {
    const response = await fetch(
      `/api/v1/search?${new URLSearchParams({ q: trimmed, kind, offset: String(offset) })}`,
      { signal: controller.signal },
    );
    if (!response.ok) throw new Error(messages.failed);
    const result: SearchResults = await response.json();
    if (controller.signal.aborted || currentKey.current !== requestedKey)
      return;
    if (offset && result.unavailable.length)
      throw new Error(messages.unavailable);
    if (offset && !result.items.length && result.next_offset != null)
      throw new Error("Neizdevās ielādēt nākamos rezultātus.");
    setData((previous) => ({
      ...result,
      items: offset
        ? Array.from(
            new Map(
              [...previous.items, ...result.items].map((hit) => [
                hitKey(hit),
                hit,
              ]),
            ).values(),
          )
        : result.items,
    }));
    setSettled(true);
  }

  useEffect(() => {
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    const q = trimmed;
    onQueryChange?.(q);
    setError("");
    setSettled(false);
    // Keep the previous results while changing categories, so the panel does
    // not collapse and pull the viewport upward during loading.
    if (q.length < 2) setData(emptyResults);
    setBusy(q.length >= 2);
    const timer = setTimeout(async () => {
      const url = new URL(window.location.href);
      if (q) url.searchParams.set("q", q);
      else url.searchParams.delete("q");
      if (kind !== "companies") url.searchParams.set("kind", kind);
      else url.searchParams.delete("kind");
      if (url.href !== window.location.href) {
        syncedParams.current = url.searchParams.toString();
        window.history.replaceState(null, "", url);
      }
      if (q.length < 2) {
        pending.current = null;
        return;
      }
      try {
        await fetchPage(0, controller, key);
      } catch (e) {
        if (!controller.signal.aborted) {
          setError(e instanceof Error ? e.message : "Meklēšana nav pieejama.");
          setData(emptyResults);
        }
      } finally {
        if (pending.current === controller) {
          pending.current = null;
          setBusy(false);
        }
      }
    }, debounceMs);
    return () => {
      clearTimeout(timer);
      controller.abort();
      pending.current?.abort();
    };
    // The request closes over its query and rejects stale responses by key.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, attempt]);

  const loadMore = useCallback(async () => {
    if (pending.current || data.next_offset == null) return;
    const controller = new AbortController();
    pending.current = controller;
    const requestedKey = currentKey.current;
    setBusy(true);
    setError("");
    try {
      await fetchPage(data.next_offset, controller, requestedKey);
    } catch (e) {
      if (!controller.signal.aborted && currentKey.current === requestedKey)
        setError(e instanceof Error ? e.message : messages.failed);
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        setBusy(false);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data.next_offset, key]);

  const retry = useCallback(() => setAttempt((value) => value + 1), []);

  return {
    query,
    setQuery,
    kind,
    kinds,
    setKind,
    trimmed,
    key,
    data,
    busy,
    settled,
    error,
    retry,
    loadMore,
  };
}
