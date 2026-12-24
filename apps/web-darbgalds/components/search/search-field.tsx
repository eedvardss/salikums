import { ArrowRight, X } from "lucide-react";
import type { LandingSearch } from "@shared/components/search/use-landing-search";
import { listSearchField } from "../workbench/marked-row";
import styles from "./search.module.css";

/** The landing search combobox. */
export default function SearchField({ search }: { search: LandingSearch }) {
  return (
    <form
      role="search"
      className={styles.field}
      onSubmit={(event) => {
        event.preventDefault();
        search.submit();
      }}
    >
      <input ref={search.input} {...listSearchField} {...search.inputProps} />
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
