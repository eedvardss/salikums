"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ArrowRight, LoaderCircle, Search, X } from "lucide-react";
import ScrollResults from "./scroll-results";
import styles from "./universal-search.module.css";

const kinds = {
  all: "Viss",
  companies: "Uzņēmumi",
  people: "Cilvēki",
  projects: "Projekti",
  procurement: "Līgumi",
  addresses: "Adreses",
  industries: "Nozares",
} as const;
const labels = {
  companies: "Uzņēmums",
  people: "Persona",
  projects: "Projekts",
  procurement: "Līguma dokuments",
  addresses: "Adrese",
  industries: "Nozare",
};
type Kind = keyof typeof kinds;
type Hit = {
  id: string;
  kind: Exclude<Kind, "all">;
  title: string;
  description: string;
  href: string;
  status?: string;
};
type Results = {
  items: Hit[];
  total: number;
  counts: Partial<Record<Kind, number | null>>;
  unavailable: Kind[];
  next_offset: number | null;
  limited?: boolean;
};
const empty: Results = {
  items: [],
  total: 0,
  counts: {},
  unavailable: [],
  next_offset: null,
};
function parseKind(value: string | null): Kind {
  return value && Object.hasOwn(kinds, value) ? (value as Kind) : "all";
}

export default function UniversalSearch() {
  const params = useSearchParams();
  const [query, setQuery] = useState(params.get("q") || "");
  const [kind, setKind] = useState<Kind>(parseKind(params.get("kind")));
  const [data, setData] = useState<Results>(empty);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [settled, setSettled] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const pending = useRef<AbortController | null>(null);
  const current = useRef("");
  const key = `${kind}:${query.trim()}`;
  current.current = key;

  useEffect(() => {
    setQuery(params.get("q") || "");
    setKind(parseKind(params.get("kind")));
  }, [params]);

  async function request(
    offset: number,
    controller: AbortController,
    requestedKey: string,
  ) {
    const response = await fetch(
      `/api/v1/search?${new URLSearchParams({ q: query.trim(), kind, offset: String(offset) })}`,
      { signal: controller.signal },
    );
    if (!response.ok)
      throw new Error("Neizdevās ielādēt rezultātus. Mēģini vēlreiz.");
    const result: Results = await response.json();
    if (controller.signal.aborted || current.current !== requestedKey) return;
    if (offset > 0 && result.unavailable.length)
      throw new Error(
        "Daļa avotu īslaicīgi nav pieejama. Mēģini ielādēt šo daļu vēlreiz.",
      );
    if (!result.items.length && result.next_offset != null)
      throw new Error("Neizdevās ielādēt nākamos rezultātus.");
    setData((previous) => ({
      ...result,
      items:
        offset === 0
          ? result.items
          : Array.from(
              new Map(
                [...previous.items, ...result.items].map((item) => [
                  `${item.kind}:${item.id}`,
                  item,
                ]),
              ).values(),
            ),
    }));
    setSettled(true);
  }

  useEffect(() => {
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    const q = query.trim();
    setError("");
    // Keep the previous panel's geometry while changing categories, so the
    // document does not collapse and pull the viewport upward during loading.
    if (q.length < 2) setData(empty);
    setSettled(false);
    setBusy(q.length >= 2);
    const timer = setTimeout(async () => {
      const url = new URL(window.location.href);
      if (q) url.searchParams.set("q", q);
      else url.searchParams.delete("q");
      if (kind !== "all") url.searchParams.set("kind", kind);
      else url.searchParams.delete("kind");
      if (url.href !== window.location.href)
        window.history.replaceState(null, "", url);
      if (q.length < 2) {
        pending.current = null;
        return;
      }
      try {
        await request(0, controller, key);
      } catch (e) {
        if (!controller.signal.aborted) {
          setData(empty);
          setError(e instanceof Error ? e.message : "Meklēšana nav pieejama.");
        }
      } finally {
        if (pending.current === controller) {
          pending.current = null;
          setBusy(false);
        }
      }
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
      pending.current?.abort();
    };
    // request uses the query/kind captured by this effect; stale results are rejected.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, retry]);

  async function loadMore() {
    if (pending.current || data.next_offset == null) return;
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setError("");
    try {
      await request(data.next_offset, controller, key);
    } catch (e) {
      if (!controller.signal.aborted && current.current === key)
        setError(
          e instanceof Error ? e.message : "Neizdevās ielādēt rezultātus.",
        );
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        setBusy(false);
      }
    }
  }

  return (
    <div className={`search-area ${styles.search}`}>
      <form
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          input.current?.focus();
          if (error) setRetry((value) => value + 1);
        }}
      >
        <label htmlFor="atlas-search" className="sr-only">
          Meklēt uzņēmumus, cilvēkus, projektus, līgumus, adreses vai nozares
        </label>
        <div className="search-box">
          <Search size={21} strokeWidth={1.7} />
          <input
            id="atlas-search"
            ref={input}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Nosaukums, vārds, numurs vai adrese"
            autoComplete="off"
            spellCheck={false}
            maxLength={200}
          />
          {query && (
            <button
              type="button"
              className="icon-button"
              aria-label="Notīrīt meklēšanu"
              onClick={() => {
                setQuery("");
                input.current?.focus();
              }}
            >
              <X size={17} />
            </button>
          )}
          <button className="search-submit" aria-label="Meklēt">
            {busy ? (
              <LoaderCircle size={19} className="spin" />
            ) : (
              <ArrowRight size={20} />
            )}
          </button>
        </div>
      </form>
      <div className={styles.kinds} aria-label="Meklēšanas veids">
        {(Object.entries(kinds) as [Kind, string][]).map(([value, label]) => (
          <button
            key={value}
            type="button"
            aria-pressed={kind === value}
            onClick={() => setKind(value)}
          >
            {label}
          </button>
        ))}
      </div>
      <nav className={styles.shortcuts} aria-label="Izpētīt datus">
        <Link href="/companies">
          <span>
            Atlasīt uzņēmumus <ArrowRight size={14} aria-hidden="true" />
          </span>
          <small>Nozare, algas un izaugsme</small>
        </Link>
        <Link href="/funding">
          <span>
            Sekot publiskajai naudai <ArrowRight size={14} aria-hidden="true" />
          </span>
          <small>ES projekti, maksājumi un līgumi</small>
        </Link>
        <Link href="/opportunities">
          <span>
            Iepirkumu plāni <ArrowRight size={14} aria-hidden="true" />
          </span>
          <small>Plānotie projektu iepirkumi</small>
        </Link>
      </nav>
      {query.trim().length > 0 && (
        <div className={styles.results}>
          <div className={styles.meta} aria-live="polite">
            {busy && !settled
              ? "Meklē…"
              : settled
                ? `${data.total.toLocaleString("lv-LV")} ${new Intl.PluralRules("lv-LV").select(data.total) === "one" ? "ieraksts" : "ieraksti"}${data.unavailable.length ? " pieejamajās sadaļās" : ""}`
                : query.trim().length < 2
                  ? "Ievadi vismaz 2 rakstzīmes."
                  : ""}
          </div>
          {settled && !!data.unavailable.length && (
            <p className={styles.notice}>
              Šobrīd nav pieejams:{" "}
              {data.unavailable.map((value) => kinds[value]).join(", ")}.{" "}
              Izvēlies pieejamu sadaļu vai{" "}
              <button
                className="text-button"
                onClick={() => setRetry((value) => value + 1)}
              >
                Mēģināt vēlreiz
              </button>
            </p>
          )}
          {error && !data.items.length && (
            <p className={styles.notice} role="alert">
              {error}{" "}
              <button
                className="text-button"
                onClick={() => setRetry((value) => value + 1)}
              >
                Mēģināt vēlreiz
              </button>
            </p>
          )}
          {settled && !busy && !data.items.length && !error && (
            <p className={styles.notice}>
              Nekas nav atrasts. Pamēģini citu nosaukumu vai numuru.
            </p>
          )}
          {!!data.items.length && (
            <ScrollResults
              label="Meklēšanas rezultāti"
              className={styles.scroll}
              hasMore={data.next_offset != null}
              loading={busy}
              error={error}
              onLoadMore={loadMore}
              resetKey={key}
            >
              <ul
                className={styles.list}
                inert={!settled}
                style={!settled ? { opacity: 0.45 } : undefined}
              >
                {data.items.map((item) => (
                  <li key={`${item.kind}:${item.id}`}>
                    <Link href={item.href} className={styles.hit}>
                      <div>
                        <strong>
                          {item.title || "Nosaukums nav norādīts"}
                        </strong>
                        <span>{item.description}</span>
                      </div>
                      {(kind === "all" || item.status === "inactive") && (
                        <span className={styles.type}>
                          {item.status === "inactive"
                            ? "Neaktīvs uzņēmums"
                            : labels[item.kind]}
                        </span>
                      )}
                      <ArrowRight size={15} aria-hidden="true" />
                    </Link>
                  </li>
                ))}
              </ul>
            </ScrollResults>
          )}
          {data.limited && (
            <p className={styles.notice}>
              Precizē meklējumu, lai atrastu pārējos ierakstus.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
