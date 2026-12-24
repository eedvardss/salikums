import type { LandingSearch } from "@shared/components/search/use-landing-search";
import { searchKinds } from "@shared/components/use-universal-search";
import styles from "./search.module.css";

/** What to search for, as a row under the field on phones. */
export default function KindChoice({
  search,
  className = "",
}: {
  search: LandingSearch;
  className?: string;
}) {
  return (
    <div
      className={`${styles.kinds} ${className}`}
      role="group"
      aria-label="Ko meklēt"
    >
      {search.kinds.map((kind) => (
        <button
          key={kind}
          type="button"
          aria-pressed={kind === search.kind}
          onClick={() => {
            search.setKind(kind);
            search.input.current?.focus();
          }}
        >
          {searchKinds[kind].label}
        </button>
      ))}
    </div>
  );
}
