"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { ArrowRight, Search, X, LoaderCircle } from "lucide-react";
import ScrollResults from "../scroll-results";

const kinds = {
  companies: ["Uzņēmumi", "Nosaukums vai numurs"],
  people: ["Cilvēki", "Vārds un uzvārds"],
  projects: ["Projekti", "Nosaukums vai numurs"],
  procurement: ["Līgumi", "Līgums vai pasūtītājs"],
  addresses: ["Adreses", "Iela vai adrese"],
  industries: ["Nozares", "Nozare vai NACE kods"],
} as const;
type Kind = keyof typeof kinds;
type Hit = {
  id: string;
  kind: Kind;
  title: string;
  description: string;
  href: string;
  status?: string;
};
type ResponseData = {
  items: Hit[];
  total: number;
  next_offset: number | null;
  unavailable: Kind[];
};
const empty: ResponseData = {
  items: [],
  total: 0,
  next_offset: null,
  unavailable: [],
};
const validKind = (value: string | null): Kind =>
  value && Object.hasOwn(kinds, value) ? (value as Kind) : "companies";

export default function PrototypeSearch() {
  const router = useRouter();
  const params = useSearchParams();
  const [query, setQuery] = useState(params.get("q") || "");
  const [kind, setKind] = useState<Kind>(validKind(params.get("kind")));
  const [data, setData] = useState<ResponseData>(empty);
  const [busy, setBusy] = useState(false);
  const [settled, setSettled] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [active, setActive] = useState(-1);
  const input = useRef<HTMLInputElement>(null);
  const pending = useRef<AbortController | null>(null);
  const identity = useRef("");
  const key = kind + ":" + query.trim();
  identity.current = key;

  useEffect(() => {
    setQuery(params.get("q") || "");
    setKind(validKind(params.get("kind")));
  }, [params]);

  async function fetchPage(
    offset: number,
    controller: AbortController,
    requestedKey: string,
  ) {
    const response = await fetch(
      "/api/v1/search?" +
        new URLSearchParams({ q: query.trim(), kind, offset: String(offset) }),
      { signal: controller.signal },
    );
    if (!response.ok) throw new Error("Neizdevās ielādēt rezultātus.");
    const result: ResponseData = await response.json();
    if (controller.signal.aborted || identity.current !== requestedKey) return;
    if (offset && result.unavailable.length)
      throw new Error("Avots īslaicīgi nav pieejams.");
    if (offset && !result.items.length && result.next_offset != null)
      throw new Error("Neizdevās ielādēt nākamos rezultātus.");
    setData((previous) => ({
      ...result,
      items: offset
        ? Array.from(
            new Map(
              [...previous.items, ...result.items].map((hit) => [
                hit.kind + hit.id,
                hit,
              ]),
            ).values(),
          )
        : result.items,
    }));
    setSettled(true);
  }

  useEffect(() => {
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    const q = query.trim();
    setActive(-1);
    setError("");
    setSettled(false);
    if (q.length < 2) setData(empty);
    setBusy(q.length >= 2);
    const timer = setTimeout(async () => {
      const url = new URL(window.location.href);
      if (q) url.searchParams.set("q", q);
      else url.searchParams.delete("q");
      if (kind !== "companies") url.searchParams.set("kind", kind);
      else url.searchParams.delete("kind");
      if (url.href !== window.location.href)
        window.history.replaceState(null, "", url);
      if (q.length < 2) {
        pending.current = null;
        return;
      }
      try {
        await fetchPage(0, controller, key);
      } catch (e) {
        if (!controller.signal.aborted) {
          setError(e instanceof Error ? e.message : "Meklēšana nav pieejama.");
          setData(empty);
        }
      } finally {
        if (pending.current === controller) {
          pending.current = null;
          setBusy(false);
        }
      }
    }, 200);
    return () => {
      clearTimeout(timer);
      controller.abort();
      pending.current?.abort();
    };
    // The request intentionally closes over its query and rejects stale responses.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, retry]);

  async function loadMore() {
    if (pending.current || data.next_offset == null) return;
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setError("");
    try {
      await fetchPage(data.next_offset, controller, key);
    } catch (e) {
      if (!controller.signal.aborted && identity.current === key)
        setError(e instanceof Error ? e.message : "Avots nav pieejams.");
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        setBusy(false);
      }
    }
  }

  useEffect(() => {
    const hit = document.getElementById("lp-hit-" + active);
    const scroller = hit?.closest<HTMLElement>(".lp-result-scroll");
    if (!hit || !scroller) return;
    const target = hit.getBoundingClientRect();
    const bounds = scroller.getBoundingClientRect();
    if (target.bottom > bounds.bottom)
      scroller.scrollTop += target.bottom - bounds.bottom;
    if (target.top < bounds.top) scroller.scrollTop -= bounds.top - target.top;
  }, [active]);

  return (
    <div className="lp-search" data-query={!!query.trim()}>
      <form
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          if (settled && data.items.length)
            router.push(data.items[Math.max(0, active)].href);
          else if (error) setRetry((value) => value + 1);
          else input.current?.focus();
        }}
      >
        <div className="lp-search-box">
          <Search size={21} strokeWidth={1.6} aria-hidden="true" />
          <input
            ref={input}
            aria-label={kinds[kind][1]}
            role="combobox"
            aria-autocomplete="list"
            aria-expanded={settled && !!data.items.length}
            aria-controls={
              settled && data.items.length ? "lp-search-results" : undefined
            }
            aria-activedescendant={active >= 0 ? "lp-hit-" + active : undefined}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={kinds[kind][1]}
            autoComplete="off"
            spellCheck={false}
            maxLength={200}
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                setQuery("");
                setActive(-1);
              }
              if (
                settled &&
                data.items.length &&
                (e.key === "ArrowDown" || e.key === "ArrowUp")
              ) {
                e.preventDefault();
                setActive((previous) =>
                  previous < 0
                    ? e.key === "ArrowDown"
                      ? 0
                      : data.items.length - 1
                    : (previous +
                        (e.key === "ArrowDown" ? 1 : -1) +
                        data.items.length) %
                      data.items.length,
                );
              }
            }}
          />
          {query && (
            <button
              type="button"
              className="lp-clear"
              aria-label="Notīrīt meklēšanu"
              onClick={() => {
                setQuery("");
                input.current?.focus();
              }}
            >
              <X size={17} />
            </button>
          )}
          <button className="lp-search-submit" aria-label="Meklēt">
            {busy ? (
              <LoaderCircle size={20} className="lp-spin" />
            ) : (
              <ArrowRight size={21} />
            )}
          </button>
        </div>
      </form>
      <div className="lp-search-kinds" aria-label="Meklēšanas veids">
        {(Object.entries(kinds) as [Kind, readonly [string, string]][]).map(
          ([value, [label]]) => (
            <button
              key={value}
              type="button"
              aria-pressed={kind === value}
              onClick={() => setKind(value)}
            >
              {label}
            </button>
          ),
        )}
      </div>
      {query.trim() && (
        <div className="lp-results">
          <p className="lp-results-count" role="status">
            {query.trim().length < 2
              ? "Ievadi vismaz 2 rakstzīmes."
              : busy && !settled
                ? "Meklē…"
                : settled
                  ? "Atrasti: " + data.total.toLocaleString("lv-LV")
                  : ""}
          </p>
          {error && !data.items.length && (
            <p className="lp-search-message" role="alert">
              {error}{" "}
              <button onClick={() => setRetry((v) => v + 1)}>
                Mēģināt vēlreiz
              </button>
            </p>
          )}
          {settled && data.unavailable.length > 0 && (
            <p className="lp-search-message">
              Avots īslaicīgi nav pieejams.{" "}
              <button onClick={() => setRetry((v) => v + 1)}>
                Mēģināt vēlreiz
              </button>
            </p>
          )}
          {settled &&
            !data.items.length &&
            !error &&
            !data.unavailable.length && (
              <p className="lp-search-message">
                Nekas nav atrasts. Pamēģini citu meklējumu.
              </p>
            )}
          {data.items.length > 0 && (
            <ScrollResults
              label="Meklēšanas rezultāti"
              className="lp-result-scroll"
              hasMore={data.next_offset != null}
              loading={busy}
              error={error}
              onLoadMore={loadMore}
              resetKey={key}
            >
              <ul
                id="lp-search-results"
                role="listbox"
                aria-label="Atrasti ieraksti"
                inert={!settled}
              >
                {data.items.map((hit, index) => (
                  <li key={hit.kind + hit.id} role="presentation">
                    <Link
                      id={"lp-hit-" + index}
                      role="option"
                      aria-selected={index === active}
                      href={hit.href}
                      className="lp-hit"
                      tabIndex={-1}
                    >
                      <span>
                        <strong>{hit.title}</strong>
                        <small>{hit.description}</small>
                      </span>
                      <ArrowRight size={17} aria-hidden="true" />
                    </Link>
                  </li>
                ))}
              </ul>
            </ScrollResults>
          )}
        </div>
      )}
    </div>
  );
}
