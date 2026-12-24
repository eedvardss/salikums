"use client";
import { useEffect, useState } from "react";
import type { MapSelection } from "../lib/map-url-state";

export type SearchKind = MapSelection["kind"];
export type SearchItem = {
  id?: string;
  code?: string;
  title?: string;
  label?: string;
  description?: string;
  href?: string;
  /** A company found only by name similarity (a typo in the query). */
  similar?: boolean;
};

const MIN_QUERY = 3;
const DEBOUNCE_MS = 350;

const isSearchQuery = (query: string) => query.trim().length >= MIN_QUERY;

/** The selection a search result points to, if it can be shown on the map. */
export function searchSelection(
  kind: SearchKind,
  item: SearchItem,
): MapSelection | null {
  const id =
    kind === "address"
      ? item.code
      : item.href?.match(/company\/(\d{5,11})/)?.[1] || item.id;
  return id ? { kind, id } : null;
}

function useSearchResults(query: string, kind: SearchKind) {
  const [items, setItems] = useState<SearchItem[]>([]);
  // The query a search last finished for. Until it matches the typed query the
  // box shows "Meklē…" instead of flashing "Nekas nav atrasts." for one render.
  const [settled, setSettled] = useState("");
  const [error, setError] = useState("");
  const key = `${kind}:${query.trim()}`;
  useEffect(() => {
    const q = query.trim();
    setItems([]);
    setSettled("");
    setError("");
    if (!isSearchQuery(q)) return;
    const abort = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const url =
          kind === "address"
            ? `/api/v1/map/search?q=${encodeURIComponent(q)}`
            : `/api/v1/search?q=${encodeURIComponent(q)}&kind=companies`;
        const response = await fetch(url, { signal: abort.signal });
        if (!response.ok) throw new Error();
        const data = await response.json();
        if (data.status === "unavailable" || data.unavailable?.length)
          throw new Error();
        if (!abort.signal.aborted) setItems(data.items);
      } catch {
        if (!abort.signal.aborted)
          setError("Meklēšana pašlaik nav pieejama. Mēģini vēlreiz.");
      } finally {
        if (!abort.signal.aborted) setSettled(`${kind}:${q}`);
      }
    }, DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [query, kind]);
  return { items, searching: isSearchQuery(query) && settled !== key, error };
}

/** The search box's text and kind, its results, and whether they cover the sidebar. */
export function useMapSearch(initialKind: SearchKind) {
  const [kind, setKind] = useState<SearchKind>(initialKind);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(false);
  const results = useSearchResults(query, kind);
  return {
    kind,
    setKind,
    query,
    setQuery,
    open: active && isSearchQuery(query),
    close: () => setActive(false),
    setActive,
    results,
  };
}

export type MapSearch = ReturnType<typeof useMapSearch>;

/** What can be looked for, with the texts of its button and field. */
export const SEARCH_KINDS: {
  value: SearchKind;
  label: string;
  fieldLabel: string;
  placeholder: string;
}[] = [
  {
    value: "address",
    label: "Adreses",
    fieldLabel: "Meklēt adresi kartē",
    placeholder: "Meklē adresi…",
  },
  {
    value: "company",
    label: "Uzņēmumi",
    fieldLabel: "Meklēt uzņēmumu kartē",
    placeholder: "Nosaukums vai reģistrācijas numurs…",
  },
];

export const searchKind = (kind: SearchKind) =>
  SEARCH_KINDS.find(({ value }) => value === kind)!;

/** The line under a result: a similar name is marked as such. */
export const searchItemNote = ({ similar, description }: SearchItem) =>
  [similar && "Līdzīgs nosaukums", description].filter(Boolean).join(" · ");

/** What the result list says instead of results; empty when there are some. */
export const searchMessage = ({
  items,
  searching,
  error,
}: MapSearch["results"]) =>
  searching ? "Meklē…" : error || (items.length ? "" : "Nekas nav atrasts.");
