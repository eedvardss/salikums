"use client";
import { useEffect, useState } from "react";
import { Search, X } from "lucide-react";
import MapHoverSurface from "./map-hover-surface";
import type { MapSelection } from "@shared/lib/map-url-state";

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

export function MapSearchBox({
  kind,
  query,
  onKindChange,
  onQueryChange,
  onActiveChange,
  onSubmit,
}: {
  kind: SearchKind;
  query: string;
  onKindChange: (kind: SearchKind) => void;
  onQueryChange: (query: string) => void;
  onActiveChange: (active: boolean) => void;
  onSubmit: () => void;
}) {
  const kindButton = (value: SearchKind, label: string) => (
    <button
      aria-pressed={kind === value}
      onClick={() => {
        onKindChange(value);
        onActiveChange(true);
      }}
    >
      {label}
    </button>
  );
  return (
    <div className="map-search-panel">
      <div className="map-search-box">
        {/* The command panel carries hover across this row and the tools below. */}
        <MapHoverSurface
          selectionKey={kind}
          hover={false}
          className="map-search-types"
          aria-label="Meklēšanas veids"
        >
          {kindButton("address", "Adreses")}
          {kindButton("company", "Uzņēmumi")}
        </MapHoverSurface>
        <div className="map-search-input">
          <Search size={19} />
          <input
            aria-label={
              kind === "address"
                ? "Meklēt adresi kartē"
                : "Meklēt uzņēmumu kartē"
            }
            placeholder={
              kind === "address"
                ? "Meklē adresi…"
                : "Nosaukums vai reģistrācijas numurs…"
            }
            value={query}
            onFocus={() => onActiveChange(true)}
            onClick={() => onActiveChange(true)}
            onChange={(event) => {
              onQueryChange(event.target.value);
              onActiveChange(true);
            }}
            onKeyDown={(event) => {
              if (event.key === "Escape") onActiveChange(false);
              if (event.key === "Enter") onSubmit();
            }}
          />
          {query && (
            <button
              aria-label="Notīrīt meklējumu"
              onClick={() => onQueryChange("")}
            >
              <X size={17} />
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

export function MapSearchResults({
  items,
  searching,
  error,
  onChoose,
}: {
  items: SearchItem[];
  searching: boolean;
  error: string;
  onChoose: (item: SearchItem) => void;
}) {
  return (
    <MapHoverSurface
      className="map-search-results"
      aria-label="Meklēšanas rezultāti"
      aria-live="polite"
    >
      {searching ? (
        <p>Meklē…</p>
      ) : error ? (
        <p role="alert">{error}</p>
      ) : !items.length ? (
        <p>Nekas nav atrasts.</p>
      ) : (
        items.map((item, index) => (
          <button
            key={item.code || item.id || index}
            onClick={() => onChoose(item)}
          >
            <span>{item.label || item.title}</span>
            {(item.description || item.similar) && (
              <small>
                {[item.similar && "Līdzīgs nosaukums", item.description]
                  .filter(Boolean)
                  .join(" · ")}
              </small>
            )}
          </button>
        ))
      )}
    </MapHoverSurface>
  );
}
