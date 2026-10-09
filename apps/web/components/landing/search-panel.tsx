"use client";

import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react";
import Link from "next/link";
import { ArrowRight, LoaderCircle, Search, X } from "lucide-react";
import ScrollResults from "../scroll-results";
import { splitCompanyTitle } from "../../lib/company-title";
import { number, plural } from "../../lib/format";
import { searchKinds, type SearchHit } from "../use-universal-search";
import { hitId, resultListId, type LandingSearch } from "./use-landing-search";
import type { RecentCompany } from "../../lib/recent-companies";
import { RecentViewTime } from "../recent-companies";
import {
  clearRecentCompanies,
  setRecentCompaniesEnabled,
} from "../use-recent-companies";

const statusLabels: Record<string, string> = { inactive: "Neaktīvs" };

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
        {status && <span className="fl-status">{status}</span>}
      </Link>
    </li>
  );
}

/**
 * One highlight that glides to the active row (pointer or arrow keys), the
 * way the map panels move theirs, instead of each row lighting up on its own.
 */
function SlidingHighlight({
  activeId,
  children,
}: {
  activeId: string | null;
  children: ReactNode;
}) {
  const list = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState<{ top: number; height: number } | null>(null);
  const [shown, setShown] = useState(false);
  // Appearing places the highlight directly; only moves between rows glide.
  const [gliding, setGliding] = useState(false);
  useLayoutEffect(() => {
    const host = list.current;
    if (!host) return;
    const measure = () => {
      const row = activeId ? document.getElementById(activeId) : null;
      if (row && host.contains(row))
        setBox({ top: row.offsetTop, height: row.offsetHeight });
      setShown(!!row);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(host);
    return () => observer.disconnect();
  }, [activeId]);
  useLayoutEffect(() => {
    if (!shown) return setGliding(false);
    const frame = requestAnimationFrame(() => setGliding(true));
    return () => cancelAnimationFrame(frame);
  }, [shown]);
  return (
    <div ref={list} className="fl-list">
      {box && (
        <span
          aria-hidden="true"
          className="fl-highlight"
          data-shown={shown || undefined}
          data-gliding={gliding || undefined}
          style={{
            height: box.height,
            transform: `translateY(${box.top}px)`,
          }}
        />
      )}
      {children}
    </div>
  );
}

/**
 * A slim scrollbar drawn over the list at the card's edge, so rows and their
 * highlight use the full width even where the system shows classic
 * scrollbars. Wheel, touch and keyboard scrolling stay native; the thumb can
 * be dragged.
 */
// Keep the thumb clear of the card's rounded bottom corner.
const THUMB_INSET_TOP = 4;
const THUMB_INSET_BOTTOM = 18;

function OverlayScrollFrame({ children }: { children: ReactNode }) {
  const frame = useRef<HTMLDivElement>(null);
  const [thumb, setThumb] = useState<{ top: number; height: number } | null>(
    null,
  );
  const drag = useRef<{ y: number; scrollTop: number } | null>(null);
  const scroller = () =>
    frame.current?.querySelector<HTMLElement>(".fl-scroll") ?? null;
  useEffect(() => {
    const host = scroller();
    if (!host) return;
    const update = () => {
      const { clientHeight, scrollHeight, scrollTop } = host;
      if (scrollHeight <= clientHeight + 1) return setThumb(null);
      const track = clientHeight - THUMB_INSET_TOP - THUMB_INSET_BOTTOM;
      const height = Math.max(32, (track * clientHeight) / scrollHeight);
      setThumb({
        height,
        top:
          THUMB_INSET_TOP +
          (scrollTop / (scrollHeight - clientHeight)) * (track - height),
      });
    };
    update();
    host.addEventListener("scroll", update, { passive: true });
    const observer = new ResizeObserver(update);
    observer.observe(host);
    const content = host.querySelector(".fl-list") ?? host.firstElementChild;
    if (content) observer.observe(content);
    return () => {
      host.removeEventListener("scroll", update);
      observer.disconnect();
    };
  }, []);
  return (
    <div ref={frame} className="fl-scroll-frame">
      {children}
      {thumb && (
        <span
          aria-hidden="true"
          className="fl-thumb"
          style={{
            height: thumb.height,
            transform: `translateY(${thumb.top}px)`,
          }}
          onPointerDown={(event) => {
            const host = scroller();
            if (!host) return;
            event.preventDefault();
            event.currentTarget.setPointerCapture(event.pointerId);
            drag.current = { y: event.clientY, scrollTop: host.scrollTop };
          }}
          onPointerMove={(event) => {
            const host = scroller();
            if (!drag.current || !host || !thumb) return;
            const travel =
              host.clientHeight -
              THUMB_INSET_TOP -
              THUMB_INSET_BOTTOM -
              thumb.height;
            const range = host.scrollHeight - host.clientHeight;
            host.scrollTop =
              drag.current.scrollTop +
              ((event.clientY - drag.current.y) / Math.max(1, travel)) * range;
          }}
          onPointerUp={() => (drag.current = null)}
          onPointerCancel={() => (drag.current = null)}
        />
      )}
    </div>
  );
}

/** Count line, messages and the bounded, progressively loaded list. */
export function ResultsBody({ search }: { search: LandingSearch }) {
  const stale = !search.settled;
  const count =
    search.state === "short"
      ? "Ievadi vismaz 2 rakstzīmes."
      : search.state === "loading" || (search.state === "ready" && stale)
        ? "Meklē…"
        : search.state === "ready"
          ? `${number(search.data.total)} ${plural(search.data.total, "rezultāts", "rezultāti")}`
          : search.state === "empty"
            ? "Nekas nav atrasts"
            : "";
  return (
    <div className="fl-results" data-stale={stale ? "" : undefined}>
      <p className="fl-count" role="status">
        {count}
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

const recentRowId = (index: number) => `recent-company-${index}`;
const RECENT_COLLAPSED = 5;
export type RecentStatus = "" | "cleared" | "off";

/**
 * Recently viewed companies in the results card while the field is empty:
 * the same rows, highlight and type as search results, so typing swaps the
 * card's content in place.
 */
export function RecentBody({
  items,
  status,
  onStatus,
}: {
  items: RecentCompany[];
  status: RecentStatus;
  onStatus: (status: RecentStatus) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const [hovered, setHovered] = useState(-1);
  const statusLine = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (status) statusLine.current?.focus({ preventScroll: true });
  }, [status]);
  if (status)
    return (
      <div className="fl-results fl-recent">
        <p ref={statusLine} className="fl-msg" role="status" tabIndex={-1}>
          {status === "cleared"
            ? "Skatīto uzņēmumu vēsture notīrīta."
            : "Skatītie uzņēmumi šajā pārlūkā vairs netiks saglabāti."}{" "}
          {status === "off" && (
            <Link href="/cookies#recent-companies">Mainīt iestatījumu</Link>
          )}
        </p>
      </div>
    );
  const now = Date.now();
  const shown = expanded ? items : items.slice(0, RECENT_COLLAPSED);
  return (
    <section
      className="fl-results fl-recent"
      aria-labelledby="recent-companies-title"
    >
      <div className="fl-count fl-recent-head">
        <h2 id="recent-companies-title">Nesen skatītie uzņēmumi</h2>
        <button
          type="button"
          className="fl-link"
          onClick={() => {
            clearRecentCompanies();
            onStatus("cleared");
          }}
        >
          Notīrīt vēsturi
        </button>
      </div>
      <SlidingHighlight activeId={hovered >= 0 ? recentRowId(hovered) : null}>
        <ul onMouseLeave={() => setHovered(-1)}>
          {shown.map((item, index) => {
            const { name, form } = splitCompanyTitle(item.name);
            return (
              <li key={item.id}>
                <Link
                  id={recentRowId(index)}
                  href={`/company/${encodeURIComponent(item.id)}`}
                  className="fl-hit"
                  style={{ "--i": index } as CSSProperties}
                  onMouseMove={() => index !== hovered && setHovered(index)}
                  onFocus={() => setHovered(index)}
                  onBlur={() => setHovered(-1)}
                >
                  <span className="fl-name" title={item.name}>
                    {name}
                  </span>
                  <RecentViewTime item={item} now={now} className="fl-form" />
                  <span className="fl-meta">
                    {form ? `${form} · ` : ""}
                    {item.id}
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      </SlidingHighlight>
      <div className="fl-recent-foot">
        {items.length > RECENT_COLLAPSED && (
          <button
            type="button"
            className="fl-link"
            aria-expanded={expanded}
            onClick={() => setExpanded(!expanded)}
          >
            {expanded ? "Rādīt mazāk" : `Rādīt visus (${items.length})`}
          </button>
        )}
        <p>
          Saraksts glabājas tikai šajā pārlūkā.{" "}
          <button
            type="button"
            className="fl-link"
            onClick={() => {
              setRecentCompaniesEnabled(false);
              onStatus("off");
            }}
          >
            Neglabāt vēsturi
          </button>
        </p>
      </div>
    </section>
  );
}
