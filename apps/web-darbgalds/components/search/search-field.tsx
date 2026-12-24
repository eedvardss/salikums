import { ArrowRight, X } from "lucide-react";
import {
  hitId,
  resultListId,
  type LandingSearch,
} from "@shared/components/search/use-landing-search";
import { searchKinds } from "@shared/components/use-universal-search";
import { listSearchField } from "../workbench/marked-row";
import styles from "./search.module.css";

/** The landing search combobox. */
export default function SearchField({ search }: { search: LandingSearch }) {
  const kind = searchKinds[search.kind];
  return (
    <form
      role="search"
      className={styles.field}
      onSubmit={(event) => {
        event.preventDefault();
        search.submit();
      }}
    >
      <input
        ref={search.input}
        {...listSearchField}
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
          className={styles.clear}
          aria-label="Notīrīt meklēšanu"
          onClick={search.clear}
        >
          <X size={18} />
        </button>
      )}
      <button className={styles.submit} aria-label="Meklēt">
        <ArrowRight size={20} />
      </button>
    </form>
  );
}
