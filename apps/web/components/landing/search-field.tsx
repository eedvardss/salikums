"use client";

import { ArrowRight, LoaderCircle, Search, X } from "lucide-react";
import { searchKinds } from "@shared/components/use-universal-search";
import {
  hitId,
  resultListId,
  type LandingSearch,
} from "@shared/components/search/use-landing-search";

/** The homepage search field: a combobox over the results list. */
export function SearchField({ search }: { search: LandingSearch }) {
  const kind = searchKinds[search.kind];
  return (
    <form
      role="search"
      className="fl-field"
      onSubmit={(event) => {
        event.preventDefault();
        search.submit();
      }}
    >
      <Search
        className="fl-field-icon"
        size={22}
        strokeWidth={1.6}
        aria-hidden="true"
      />
      <input
        ref={search.input}
        className="fl-input"
        role="combobox"
        aria-label={`${kind.label}: ${kind.placeholder}`}
        aria-autocomplete="list"
        aria-expanded={search.listReady}
        aria-controls={search.listReady ? resultListId : undefined}
        aria-activedescendant={
          search.active >= 0 ? hitId(search.active) : undefined
        }
        value={search.query}
        onChange={(event) => search.setQuery(event.target.value)}
        onKeyDown={search.onKeyDown}
        placeholder={kind.placeholder}
        autoComplete="off"
        spellCheck={false}
        maxLength={200}
      />
      {search.query && (
        <button
          type="button"
          className="fl-clear"
          aria-label="Notīrīt meklēšanu"
          onClick={search.clear}
        >
          <X size={18} />
        </button>
      )}
      <button className="fl-submit" aria-label="Meklēt">
        {search.busy ? (
          <LoaderCircle size={22} className="lp-spin" />
        ) : (
          <ArrowRight size={22} />
        )}
      </button>
    </form>
  );
}
