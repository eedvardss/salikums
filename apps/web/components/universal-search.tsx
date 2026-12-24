"use client";

import Link from "next/link";
import { useRef } from "react";
import { ArrowRight, LoaderCircle, Search, X } from "lucide-react";
import ScrollResults from "@shared/components/scroll-results";
import { number, plural } from "@shared/lib/format";
import {
  searchKinds,
  useUniversalSearch,
} from "@shared/components/use-universal-search";
import styles from "./universal-search.module.css";

export default function UniversalSearch() {
  const input = useRef<HTMLInputElement>(null);
  const {
    query,
    setQuery,
    kind,
    kinds,
    setKind,
    trimmed,
    key,
    data,
    busy,
    settled,
    error,
    retry,
    loadMore,
  } = useUniversalSearch({
    debounceMs: 250,
    messages: {
      failed: "Neizdevās ielādēt rezultātus. Mēģini vēlreiz.",
      unavailable:
        "Daļa avotu īslaicīgi nav pieejama. Mēģini ielādēt šo daļu vēlreiz.",
    },
  });

  return (
    <div className={`search-area ${styles.search}`}>
      <form
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          input.current?.focus();
          if (error) retry();
        }}
      >
        <label htmlFor="atlas-search" className="sr-only">
          Meklēt uzņēmumus, {kinds.includes("people") && "cilvēkus, "}projektus,
          līgumus, adreses vai nozares
        </label>
        <div className="search-box">
          <Search size={21} strokeWidth={1.7} />
          <input
            id="atlas-search"
            ref={input}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={
              kinds.includes("people")
                ? "Nosaukums, vārds, numurs vai adrese"
                : "Nosaukums, numurs vai adrese"
            }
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
        {kinds.map((value) => (
          <button
            key={value}
            type="button"
            aria-pressed={kind === value}
            onClick={() => setKind(value)}
          >
            {searchKinds[value].label}
          </button>
        ))}
      </div>
      {trimmed.length > 0 && (
        <div className={styles.results}>
          <div className={styles.meta} aria-live="polite">
            {busy && !settled
              ? "Meklē…"
              : settled
                ? `${number(data.total)} ${plural(data.total, "ieraksts", "ieraksti")}${data.unavailable.length ? " pieejamajās sadaļās" : ""}`
                : trimmed.length < 2
                  ? "Ievadi vismaz 2 rakstzīmes."
                  : ""}
          </div>
          {settled && !!data.unavailable.length && (
            <p className={styles.notice}>
              Šobrīd nav pieejams:{" "}
              {data.unavailable
                .map((value) => searchKinds[value].label)
                .join(", ")}
              . Izvēlies pieejamu sadaļu vai{" "}
              <button className="text-button" onClick={retry}>
                Mēģināt vēlreiz
              </button>
            </p>
          )}
          {error && !data.items.length && (
            <p className={styles.notice} role="alert">
              {error}{" "}
              <button className="text-button" onClick={retry}>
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
                      {item.similar && (
                        <span className={styles.type}>Līdzīgs nosaukums</span>
                      )}
                      {item.status === "inactive" && (
                        <span className={styles.type}>Neaktīvs uzņēmums</span>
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
