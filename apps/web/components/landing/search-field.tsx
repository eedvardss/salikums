"use client";

import { ArrowRight, LoaderCircle, Search, X } from "lucide-react";
import type { LandingSearch } from "@shared/components/search/use-landing-search";

/** The homepage search field: a combobox over the results list. */
export function SearchField({ search }: { search: LandingSearch }) {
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
      <input ref={search.input} className="fl-input" {...search.inputProps} />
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
