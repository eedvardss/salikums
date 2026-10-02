"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { ArrowRight, LoaderCircle, Search, X } from "lucide-react";
import ScrollResults from "../scroll-results";
import { splitCompanyTitle } from "../../lib/company-title";
import {
  hitId,
  kindKeys,
  type LandingSearch,
  type SearchHit,
} from "./use-landing-search";

const statusLabels: Record<string, string> = { inactive: "Neaktīvs" };

export function resultCount(total: number) {
  const word =
    total % 10 === 1 && total % 100 !== 11 ? "rezultāts" : "rezultāti";
  return `${total.toLocaleString("lv-LV")} ${word}`;
}

/** One search field for every Fokuss design: a combobox over the shared hook. */
export function SearchField({
  s,
  leading,
  icon = true,
  asQuestion = false,
}: {
  s: LandingSearch;
  leading?: ReactNode;
  icon?: boolean;
  /** Use the category's question as the placeholder (typographic designs). */
  asQuestion?: boolean;
}) {
  const kind = s.kinds[s.kind];
  const listId = s.idPrefix + "-list";
  return (
    <form
      role="search"
      className="fl-field"
      onSubmit={(event) => {
        event.preventDefault();
        s.submit();
      }}
    >
      {leading}
      {icon && (
        <Search
          className="fl-field-icon"
          size={22}
          strokeWidth={1.6}
          aria-hidden="true"
        />
      )}
      <input
        ref={s.input}
        className="fl-input"
        role="combobox"
        aria-label={`${kind.label}: ${kind.placeholder}`}
        aria-autocomplete="list"
        aria-expanded={s.listReady}
        aria-controls={s.listReady ? listId : undefined}
        aria-activedescendant={
          s.active >= 0 ? hitId(s.idPrefix, s.active) : undefined
        }
        value={s.query}
        onChange={(event) => s.setQuery(event.target.value)}
        onKeyDown={s.onKeyDown}
        placeholder={asQuestion ? kind.question : kind.placeholder}
        autoComplete="off"
        spellCheck={false}
        maxLength={200}
      />
      {s.query && (
        <button
          type="button"
          className="fl-clear"
          aria-label="Notīrīt meklēšanu"
          onClick={s.clear}
        >
          <X size={18} />
        </button>
      )}
      <button className="fl-submit" aria-label="Meklēt">
        {s.busy ? (
          <LoaderCircle size={22} className="lp-spin" />
        ) : (
          <ArrowRight size={22} />
        )}
      </button>
    </form>
  );
}

/** Text-only category switch; the selected one is marked by weight and an underline. */
export function CategoryRow({
  s,
  mapHref,
  className = "",
}: {
  s: LandingSearch;
  mapHref?: string;
  className?: string;
}) {
  return (
    <div className={`fl-cats ${className}`}>
      <div role="group" aria-label="Meklēšanas veids" className="fl-cats-group">
        {kindKeys.map((key) => (
          <button
            key={key}
            type="button"
            aria-pressed={s.kind === key}
            onClick={() => s.setKind(key)}
          >
            {s.kinds[key].label}
          </button>
        ))}
      </div>
      {mapHref && (
        <Link href={mapHref} className="fl-cats-map">
          Karte <ArrowRight size={15} aria-hidden="true" />
        </Link>
      )}
    </div>
  );
}

function Hit({
  hit,
  index,
  s,
}: {
  hit: SearchHit;
  index: number;
  s: LandingSearch;
}) {
  const company = hit.kind === "companies";
  const { name, form } = company
    ? splitCompanyTitle(hit.title)
    : { name: hit.title, form: null };
  const status = hit.status ? statusLabels[hit.status] : undefined;
  return (
    <li role="presentation">
      <Link
        id={hitId(s.idPrefix, index)}
        role="option"
        aria-selected={index === s.active}
        href={hit.kind === "addresses" ? `/map?address=${hit.id}` : hit.href}
        className="fl-hit"
        tabIndex={-1}
        data-inactive={status ? "" : undefined}
        style={{ "--i": index } as React.CSSProperties}
        onMouseMove={() => index !== s.active && s.setActive(index)}
      >
        <span className="fl-name" title={name}>
          {name}
        </span>
        {form && <span className="fl-form">{form}</span>}
        <span className="fl-meta" title={hit.description}>
          {hit.description}
        </span>
        {status && <span className="fl-status">{status}</span>}
      </Link>
    </li>
  );
}

/** Count line, messages and the bounded, progressively loaded list. */
export function ResultsBody({ s }: { s: LandingSearch }) {
  const stale = !s.settled;
  const count =
    s.state === "short"
      ? "Ievadi vismaz 2 rakstzīmes."
      : s.state === "loading" || (s.state === "ready" && stale)
        ? "Meklē…"
        : s.state === "ready"
          ? resultCount(s.data.total)
          : s.state === "empty"
            ? "Nekas nav atrasts"
            : "";
  return (
    <div className="fl-results" data-stale={stale ? "" : undefined}>
      <p className="fl-count" role="status">
        {count}
      </p>
      {s.state === "empty" && (
        <p className="fl-msg">
          Pamēģini citu rakstību vai citu meklēšanas veidu.
        </p>
      )}
      {(s.state === "error" || s.state === "unavailable") && (
        <p className="fl-msg" role="alert">
          {s.state === "error" ? s.error : "Avots īslaicīgi nav pieejams."}{" "}
          <button type="button" onClick={s.retry}>
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      {s.data.items.length > 0 && (
        <ScrollResults
          label="Meklēšanas rezultāti"
          className="fl-scroll"
          hasMore={s.data.next_offset != null}
          loading={s.busy && s.settled}
          error={s.settled ? s.error : ""}
          onLoadMore={s.loadMore}
          resetKey={s.key}
        >
          <ul
            id={s.idPrefix + "-list"}
            role="listbox"
            aria-label="Atrasti ieraksti"
            inert={stale}
          >
            {s.data.items.map((hit, index) => (
              <Hit key={hit.kind + hit.id} hit={hit} index={index} s={s} />
            ))}
          </ul>
        </ScrollResults>
      )}
    </div>
  );
}
