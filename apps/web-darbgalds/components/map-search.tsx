"use client";
import { Search, X } from "lucide-react";
import { listSearchField, walkRows } from "./workbench/marked-row";
import styles from "./map-search.module.css";
import {
  SEARCH_KINDS,
  searchItemNote,
  searchKind,
  searchMessage,
  type MapSearch as SearchState,
  type SearchItem,
} from "@shared/components/use-map-search";

/** What to look for and the field itself; matches drop below them. */
export default function MapSearch({
  search,
  onChoose,
  onSubmit,
}: {
  search: SearchState;
  onChoose: (item: SearchItem) => void;
  onSubmit: () => void;
}) {
  const { kind, query, setActive } = search;
  const chosen = searchKind(kind);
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
          {SEARCH_KINDS.map(({ value, label }) => (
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
            aria-label={chosen.fieldLabel}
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
  results,
  onChoose,
}: {
  results: SearchState["results"];
  onChoose: (item: SearchItem) => void;
}) {
  const { items, searching, error } = results;
  const message = searchMessage(results);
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
              {searchItemNote(item) && <small>{searchItemNote(item)}</small>}
            </button>
          </div>
        ))
      )}
    </div>
  );
}
