import Link from "next/link";
import {
  emptySearchHint,
  hitId,
  resultListId,
  type LandingSearch,
} from "@shared/components/search/use-landing-search";
import ScrollResults from "@shared/components/scroll-results";
import type { SearchHit } from "@shared/components/use-universal-search";
import { splitCompanyTitle } from "@shared/lib/company-title";
import styles from "./search.module.css";

/** Matches of the typed query, loaded page by page; nothing while it is empty. */
export default function SearchResults({
  search,
  className = "",
}: {
  search: LandingSearch;
  className?: string;
}) {
  if (search.state === "idle") return null;
  return (
    <div className={`${styles.results} ${className}`}>
      <p className={styles.status} role="status">
        {search.status}
        {search.state === "empty" && `. ${emptySearchHint}`}
      </p>
      {search.failure && (
        <p className={styles.status} role="alert">
          {search.failure}{" "}
          <button type="button" onClick={search.retry}>
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      {search.data.items.length > 0 && (
        <ScrollResults
          label="Meklēšanas rezultāti"
          className={styles.scroll}
          hasMore={search.data.next_offset != null}
          loading={search.busy && search.settled}
          error={search.settled ? search.error : ""}
          onLoadMore={search.loadMore}
          resetKey={search.key}
        >
          <ul
            id={resultListId}
            role="listbox"
            aria-label="Atrasti ieraksti"
            inert={!search.settled}
          >
            {search.data.items.map((hit, index) => (
              <Hit
                key={hit.kind + hit.id}
                hit={hit}
                index={index}
                active={index === search.active}
                onPoint={() => search.setActive(index)}
              />
            ))}
          </ul>
        </ScrollResults>
      )}
    </div>
  );
}

function Hit({
  hit,
  index,
  active,
  onPoint,
}: {
  hit: SearchHit;
  index: number;
  active: boolean;
  onPoint: () => void;
}) {
  const { name, form } =
    hit.kind === "companies"
      ? splitCompanyTitle(hit.title)
      : { name: hit.title, form: null };
  const notes = [
    hit.similar && "Līdzīgs nosaukums",
    hit.status === "inactive" && "Neaktīvs",
  ].filter(Boolean);
  return (
    <li role="presentation">
      <Link
        id={hitId(index)}
        role="option"
        aria-selected={active}
        href={hit.href}
        className={styles.hit}
        tabIndex={-1}
        onMouseMove={() => !active && onPoint()}
      >
        <strong>
          {name}
          {form && <small> {form}</small>}
        </strong>
        <span>{[...notes, hit.description].join(" · ")}</span>
      </Link>
    </li>
  );
}
