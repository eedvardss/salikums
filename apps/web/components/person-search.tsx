"use client";

import { useRef, useState } from "react";
import { ArrowRight, Search, X, LoaderCircle, UserRound } from "lucide-react";
import PersonSearchRow from "./person-search-row";
import ScrollResults from "./scroll-results";
import { useSearchExample } from "./search-example";
import {
  minimumQueryLength,
  usePersonSearch,
} from "@shared/components/people-search/use-person-search";

const personExamples = ["Vārds Uzvārds", "Uzvārds Vārds"];

export default function PersonSearch() {
  const search = usePersonSearch();
  const { query, changeQuery, result, loading, searched, error } = search;
  const [focused, setFocused] = useState(false);
  const example = useSearchExample(!query && !focused, personExamples);
  const input = useRef<HTMLInputElement>(null);

  return (
    <div className="search-area person-search">
      <form
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          input.current?.focus();
          if (error) search.retry();
        }}
      >
        <label htmlFor="person-search" className="sr-only">
          Meklēt personu pēc vārda un uzvārda
        </label>
        <div
          className="search-box"
          onFocusCapture={() => setFocused(true)}
          onBlurCapture={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget))
              setFocused(false);
          }}
        >
          <Search size={21} strokeWidth={1.7} />
          <div className="search-input-wrap">
            <input
              id="person-search"
              ref={input}
              value={query}
              maxLength={200}
              onChange={(event) => changeQuery(event.target.value)}
              placeholder={example === null ? "Vārds un uzvārds" : ""}
              autoComplete="off"
              spellCheck={false}
            />
            {example !== null && (
              <span className="search-example" aria-hidden="true">
                {example}
                <span className="search-example-caret" />
              </span>
            )}
          </div>
          {query && (
            <button
              type="button"
              className="icon-button"
              aria-label="Notīrīt meklēšanu"
              onClick={() => {
                changeQuery("");
                input.current?.focus();
              }}
            >
              <X size={17} />
            </button>
          )}
          <button className="search-submit" aria-label="Meklēt">
            {loading ? (
              <LoaderCircle size={19} className="spin" />
            ) : (
              <ArrowRight size={20} />
            )}
          </button>
        </div>
      </form>
      <div className="search-meta" aria-live="polite">
        {searchStatus(search)}
      </div>
      {error && result.items.length === 0 && (
        <div className="search-message" role="alert">
          <p>{error}</p>
          <button className="text-button" onClick={search.retry}>
            Mēģināt vēlreiz
          </button>
        </div>
      )}
      {searched && !loading && result.items.length === 0 && (
        <div className="search-message">
          <UserRound size={24} />
          <h2>Persona nav atrasta</h2>
          <p>Pārbaudi rakstību vai meklē tikai pēc uzvārda.</p>
        </div>
      )}
      {result.items.length > 0 && (
        <div className="search-results">
          <ScrollResults
            label="Personu meklēšanas rezultāti"
            hasMore={search.hasMore}
            loading={loading || search.loadingMore}
            error={error}
            onLoadMore={search.loadMore}
            resetKey={query.trim()}
          >
            <ul>
              {result.items.map((person) => (
                <li key={person.reference}>
                  <PersonSearchRow person={person} query={query} />
                </li>
              ))}
            </ul>
          </ScrollResults>
          {search.capped && (
            <p className="source-note">
              Precizē meklējumu, lai atrastu personu.
            </p>
          )}
        </div>
      )}
    </div>
  );
}

/** "Meklē personas…", "42 rezultāti · parādīti 20" or how much more to type. */
function searchStatus({
  query,
  result,
  loading,
  searched,
}: ReturnType<typeof usePersonSearch>) {
  if (loading) return "Meklē personas…";
  if (searched) {
    const total = result.total.toLocaleString("lv-LV");
    const unit = result.total === 1 ? "rezultāts" : "rezultāti";
    const shown = result.items.length;
    return `${total} ${unit}${result.total > shown ? ` · parādīti ${shown}` : ""}`;
  }
  const typed = query.trim().length;
  return typed > 0 && typed < minimumQueryLength
    ? "Ievadi vismaz 3 rakstzīmes."
    : null;
}
