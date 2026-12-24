"use client";

import type { CSSProperties } from "react";
import Link from "next/link";
import { splitCompanyTitle } from "@shared/lib/company-title";
import { number, plural } from "@shared/lib/format";
import ScrollResults from "../scroll-results";
import type { SearchHit } from "@shared/components/use-universal-search";
import OverlayScrollFrame from "./overlay-scroll-frame";
import SlidingHighlight from "./sliding-highlight";
import {
  hitId,
  resultListId,
  type LandingSearch,
} from "@shared/components/search/use-landing-search";

const statusLabels: Record<string, string> = { inactive: "Neaktīvs" };

/** Count line, messages and the bounded, progressively loaded list. */
export function ResultsBody({ search }: { search: LandingSearch }) {
  const stale = !search.settled;
  return (
    <div className="fl-results" data-stale={stale ? "" : undefined}>
      <p className="fl-count" role="status">
        {countLine(search)}
      </p>
      {search.state === "empty" && (
        <p className="fl-msg">
          Pamēģini citu rakstību vai citu meklēšanas veidu.
        </p>
      )}
      {(search.state === "error" || search.state === "unavailable") && (
        <p className="fl-msg" role="alert">
          {search.state === "error"
            ? search.error
            : "Avots īslaicīgi nav pieejams."}{" "}
          <button type="button" onClick={search.retry}>
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      {search.data.items.length > 0 && (
        <OverlayScrollFrame>
          <ScrollResults
            label="Meklēšanas rezultāti"
            className="fl-scroll"
            hasMore={search.data.next_offset != null}
            loading={search.busy && search.settled}
            error={search.settled ? search.error : ""}
            onLoadMore={search.loadMore}
            resetKey={search.key}
          >
            <SlidingHighlight
              activeId={search.active >= 0 ? hitId(search.active) : null}
            >
              <ul
                id={resultListId}
                role="listbox"
                aria-label="Atrasti ieraksti"
                inert={stale}
              >
                {search.data.items.map((hit, index) => (
                  <Hit
                    key={hit.kind + hit.id}
                    hit={hit}
                    index={index}
                    search={search}
                  />
                ))}
              </ul>
            </SlidingHighlight>
          </ScrollResults>
        </OverlayScrollFrame>
      )}
    </div>
  );
}

/** "42 rezultāti", or what the search is waiting for. */
function countLine({ state, settled, data }: LandingSearch) {
  switch (state) {
    case "short":
      return "Ievadi vismaz 2 rakstzīmes.";
    case "loading":
      return "Meklē…";
    case "ready":
      return settled
        ? `${number(data.total)} ${plural(data.total, "rezultāts", "rezultāti")}`
        : "Meklē…";
    case "empty":
      return "Nekas nav atrasts";
    default:
      return "";
  }
}

function Hit({
  hit,
  index,
  search,
}: {
  hit: SearchHit;
  index: number;
  search: LandingSearch;
}) {
  const company = hit.kind === "companies";
  const { name, form } = company
    ? splitCompanyTitle(hit.title)
    : { name: hit.title, form: null };
  const status = hit.status ? statusLabels[hit.status] : undefined;
  return (
    <li role="presentation">
      <Link
        id={hitId(index)}
        role="option"
        aria-selected={index === search.active}
        href={hit.kind === "addresses" ? `/map?address=${hit.id}` : hit.href}
        className="fl-hit"
        tabIndex={-1}
        data-inactive={status ? "" : undefined}
        style={{ "--i": index } as CSSProperties}
        onMouseMove={() => index !== search.active && search.setActive(index)}
      >
        <span className="fl-name" title={name}>
          {name}
        </span>
        {form && <span className="fl-form">{form}</span>}
        <span className="fl-meta" title={hit.description}>
          {hit.description}
        </span>
        {(status || hit.similar) && (
          <span className="fl-status">
            {[hit.similar && "Līdzīgs nosaukums", status]
              .filter(Boolean)
              .join(" · ")}
          </span>
        )}
      </Link>
    </li>
  );
}
