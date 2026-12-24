"use client";
import { useEffect, useState } from "react";
import { Search, X } from "lucide-react";
import { listSearchField, walkRows } from "./workbench/marked-row";
import styles from "./map-search.module.css";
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

const KINDS: { value: SearchKind; label: string; placeholder: string }[] = [
  { value: "address", label: "Adreses", placeholder: "Meklē adresi…" },
  {
    value: "company",
    label: "Uzņēmumi",
    placeholder: "Nosaukums vai reģistrācijas numurs…",
  },
];

/** What to look for and the field itself; matches drop below them. */
export default function MapSearch({
  search,
  onChoose,
  onSubmit,
}: {
  search: ReturnType<typeof useMapSearch>;
  onChoose: (item: SearchItem) => void;
  onSubmit: () => void;
}) {
  const { kind, query, setActive } = search;
  const chosen = KINDS.find(({ value }) => value === kind)!;
  return (
    <>
      {search.open && (
        <button
          type="button"
          className={styles.backdrop}
          tabIndex={-1}
          aria-label="Aizvērt meklēšanas rezultātus"
          onClick={search.close}
        />
      )}
      <div
        className={styles.search}
        role="search"
        onKeyDown={(event) => {
          if (event.key === "Escape") search.close();
          walkRows(event);
        }}
      >
        <div
          className={styles.kinds}
          role="group"
          aria-label="Meklēšanas veids"
        >
          {KINDS.map(({ value, label }) => (
            <button
              key={value}
              type="button"
              aria-pressed={kind === value}
              onClick={() => {
                search.setKind(value);
                setActive(true);
              }}
            >
              {label}
            </button>
          ))}
        </div>
        <div className={styles.field}>
          <Search size={18} aria-hidden="true" />
          <input
            {...listSearchField}
            aria-label={
              kind === "address"
                ? "Meklēt adresi kartē"
                : "Meklēt uzņēmumu kartē"
            }
            placeholder={chosen.placeholder}
            value={query}
            autoComplete="off"
            onFocus={() => setActive(true)}
            onClick={() => setActive(true)}
            onChange={(event) => {
              search.setQuery(event.target.value);
              setActive(true);
            }}
            onKeyDown={(event) => {
              if (event.key === "Enter") onSubmit();
            }}
          />
          {query && (
            <button
              type="button"
              aria-label="Notīrīt meklējumu"
              onClick={() => search.setQuery("")}
            >
              <X size={18} aria-hidden="true" />
            </button>
          )}
        </div>
        {search.open && (
          <SearchResults results={search.results} onChoose={onChoose} />
        )}
      </div>
    </>
  );
}

function SearchResults({
  results: { items, searching, error },
  onChoose,
}: {
  results: ReturnType<typeof useSearchResults>;
  onChoose: (item: SearchItem) => void;
}) {
  const message = searching
    ? "Meklē…"
    : error || (items.length ? "" : "Nekas nav atrasts.");
  return (
    <div
      className={styles.results}
      role="group"
      aria-label="Meklēšanas rezultāti"
      aria-live="polite"
    >
      {message ? (
        <p role={error && !searching ? "alert" : undefined}>{message}</p>
      ) : (
        items.map((item, index) => (
          <div key={item.code || item.id || index} data-row>
            <button type="button" onClick={() => onChoose(item)}>
              {item.label || item.title}
              {(item.description || item.similar) && (
                <small>
                  {[item.similar && "Līdzīgs nosaukums", item.description]
                    .filter(Boolean)
                    .join(" · ")}
                </small>
              )}
            </button>
          </div>
        ))
      )}
    </div>
  );
}
