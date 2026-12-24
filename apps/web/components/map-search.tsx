"use client";
import { Search, X } from "lucide-react";
import MapHoverSurface from "./map-hover-surface";
import {
  SEARCH_KINDS,
  searchItemNote,
  searchKind,
  searchMessage,
  type MapSearch,
  type SearchItem,
} from "@shared/components/use-map-search";

export function MapSearchBox({
  search,
  onSubmit,
}: {
  search: MapSearch;
  onSubmit: () => void;
}) {
  const { kind, query, setActive } = search;
  const chosen = searchKind(kind);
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
          {SEARCH_KINDS.map(({ value, label }) => (
            <button
              key={value}
              aria-pressed={kind === value}
              onClick={() => {
                search.setKind(value);
                setActive(true);
              }}
            >
              {label}
            </button>
          ))}
        </MapHoverSurface>
        <div className="map-search-input">
          <Search size={19} />
          <input
            aria-label={chosen.fieldLabel}
            placeholder={chosen.placeholder}
            value={query}
            onFocus={() => setActive(true)}
            onClick={() => setActive(true)}
            onChange={(event) => {
              search.setQuery(event.target.value);
              setActive(true);
            }}
            onKeyDown={(event) => {
              if (event.key === "Escape") setActive(false);
              if (event.key === "Enter") onSubmit();
            }}
          />
          {query && (
            <button
              aria-label="Notīrīt meklējumu"
              onClick={() => search.setQuery("")}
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
  results,
  onChoose,
}: {
  results: MapSearch["results"];
  onChoose: (item: SearchItem) => void;
}) {
  const { items, searching, error } = results;
  const message = searchMessage(results);
  return (
    <MapHoverSurface
      className="map-search-results"
      aria-label="Meklēšanas rezultāti"
      aria-live="polite"
    >
      {message ? (
        <p role={error && !searching ? "alert" : undefined}>{message}</p>
      ) : (
        items.map((item, index) => (
          <button
            key={item.code || item.id || index}
            onClick={() => onChoose(item)}
          >
            <span>{item.label || item.title}</span>
            {searchItemNote(item) && <small>{searchItemNote(item)}</small>}
          </button>
        ))
      )}
    </MapHoverSurface>
  );
}
