"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams, useRouter } from "next/navigation";
import {
  ArrowRight,
  Search as SearchIcon,
  X,
  LoaderCircle,
  Building2,
  AlertCircle,
} from "lucide-react";
import type { Company } from "@/lib/types";
import { useSearchExample } from "./search-example";
import ScrollResults from "./scroll-results";
export default function Search({ compact = false }: { compact?: boolean }) {
  const params = useSearchParams();
  const router = useRouter();
  const [query, setQuery] = useState(params.get("q") || "");
  const [focused, setFocused] = useState(false);
  const example = useSearchExample(!compact && !query && !focused);
  const [items, setItems] = useState<Company[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [searched, setSearched] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const latestQuery = useRef(query);
  const moreRequest = useRef<AbortController | null>(null);
  latestQuery.current = query;
  const [loadingMore, setLoadingMore] = useState(false);
  useEffect(() => {
    setQuery(params.get("q") || "");
  }, [params]);
  async function loadMore() {
    if (
      moreRequest.current ||
      loading ||
      total <= items.length ||
      items.length >= 10000
    )
      return;
    const requested = query;
    const offset = items.length;
    const controller = new AbortController();
    moreRequest.current = controller;
    setLoadingMore(true);
    setError("");
    try {
      const response = await fetch(
        `/api/v1/companies?q=${encodeURIComponent(query.trim())}&limit=30&offset=${offset}`,
        { signal: controller.signal },
      );
      if (!response.ok) throw new Error("Neizdevās ielādēt nākamos uzņēmumus.");
      const result = await response.json();
      if (!controller.signal.aborted && latestQuery.current === requested) {
        if (result.items.length === 0 && result.total > offset)
          throw new Error("Neizdevās ielādēt nākamos uzņēmumus.");
        setItems((current) => [...current, ...result.items]);
        setTotal(result.total);
      }
    } catch (e) {
      if (!controller.signal.aborted && latestQuery.current === requested)
        setError(
          e instanceof Error ? e.message : "Neizdevās ielādēt rezultātus.",
        );
    } finally {
      if (moreRequest.current === controller) {
        moreRequest.current = null;
        setLoadingMore(false);
      }
    }
  }
  useEffect(() => {
    moreRequest.current?.abort();
    moreRequest.current = null;
    setLoadingMore(false);
    const q = query.trim();
    if (q.length < 2) {
      if (!compact) {
        const url = new URL(window.location.href);
        if (q) url.searchParams.set("q", q);
        else url.searchParams.delete("q");
        window.history.replaceState(null, "", url);
      }
      setItems([]);
      setSearched(false);
      setLoading(false);
      setError("");
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    setError("");
    const timer = setTimeout(async () => {
      if (!compact) {
        const url = new URL(window.location.href);
        url.searchParams.set("q", q);
        window.history.replaceState(null, "", url);
      }
      try {
        const response = await fetch(
          `/api/v1/companies?q=${encodeURIComponent(q)}&limit=30`,
          { signal: controller.signal },
        );
        if (!response.ok)
          throw new Error("Meklēšana šobrīd nav pieejama. Mēģini vēlreiz.");
        const data = await response.json();
        if (controller.signal.aborted || latestQuery.current !== query) return;
        if (data.items.length === 0 && data.total > 0)
          throw new Error("Neizdevās ielādēt rezultātus. Mēģini vēlreiz.");
        setItems(data.items);
        setTotal(data.total);
        setSearched(true);
      } catch (e) {
        if (!controller.signal.aborted) {
          setError(
            e instanceof Error ? e.message : "Neizdevās ielādēt rezultātus.",
          );
          setItems([]);
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
      moreRequest.current?.abort();
    };
  }, [query, compact]);
  return (
    <div
      className={`search-area ${compact ? "compact" : ""} ${query ? "has-query" : ""}`}
    >
      <form
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          if (compact) router.push(`/?q=${encodeURIComponent(query)}`);
          else input.current?.focus();
        }}
      >
        <label
          htmlFor={compact ? "company-search-small" : "company-search"}
          className="sr-only"
        >
          Meklēt uzņēmumu pēc nosaukuma vai reģistrācijas numura
        </label>
        <div
          className="search-box"
          onFocusCapture={() => setFocused(true)}
          onBlurCapture={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget)) setFocused(false);
          }}
        >
          <SearchIcon size={21} strokeWidth={1.7} />
          <div className="search-input-wrap">
            <input
              id={compact ? "company-search-small" : "company-search"}
              ref={input}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={
                example === null ? "Nosaukums vai reģistrācijas numurs" : ""
              }
              autoComplete="off"
              spellCheck={false}
            />
            {example !== null && (
              <span className="search-example" aria-hidden="true">
                {example}
                <span className="search-example-caret" />
              </span>
            )}
          </div>
          {query && (
            <button
              type="button"
              className="icon-button"
              aria-label="Notīrīt meklēšanu"
              onClick={() => {
                setQuery("");
                if (!compact) window.history.replaceState(null, "", "/");
                input.current?.focus();
              }}
            >
              <X size={17} />
            </button>
          )}
          <button className="search-submit" aria-label="Meklēt">
            {loading ? (
              <LoaderCircle size={19} className="spin" />
            ) : (
              <ArrowRight size={20} />
            )}
          </button>
        </div>
      </form>
      {!compact && (
        <Link className="home-discovery-link" href="/companies">
          Atlasīt pēc nozares, vietas vai apgrozījuma <ArrowRight size={16} />
        </Link>
      )}
      {!compact && (
        <>
          <div className="search-meta" aria-live="polite">
            {loading
              ? "Meklē uzņēmumus…"
              : error
                ? ""
                : searched
                  ? `${total.toLocaleString("lv-LV")} ${total === 1 ? "uzņēmums" : "uzņēmumi"}${total > items.length ? ` · parādīti ${items.length}` : ""}`
                  : query.length === 1
                    ? "Ievadi vismaz 2 rakstzīmes."
                    : null}
          </div>
          {error && items.length === 0 ? (
            <div className="search-message" role="alert">
              <AlertCircle size={20} />
              <p>{error}</p>
              <button
                className="text-button"
                onClick={() => setQuery((q) => q + " ")}
              >
                Mēģināt vēlreiz
              </button>
            </div>
          ) : searched && !loading && items.length === 0 ? (
            <div className="search-message">
              <Building2 size={24} />
              <h2>Uzņēmums nav atrasts</h2>
              <p>Pārbaudi nosaukumu vai meklē pēc reģistrācijas numura.</p>
            </div>
          ) : items.length > 0 ? (
            <div className={`search-results ${loading ? "is-loading" : ""}`}>
              <ScrollResults
                className="search-results-scroll"
                label="Meklēšanas rezultāti"
                hasMore={total > items.length && items.length < 10000}
                loading={loading || loadingMore}
                error={error}
                onLoadMore={loadMore}
                resetKey={query.trim()}
              >
                <ul>
                  {items.map((company) => (
                    <li key={company.registration_number}>
                      <Link href={`/company/${company.registration_number}`}>
                        <div className="result-body">
                          <h2>{company.name}</h2>
                          <p>
                            <span>{company.registration_number}</span>
                            <span className="result-address">
                              {company.address}
                            </span>
                          </p>
                        </div>
                        <span
                          className={`status ${company.status === "active" ? "active" : "inactive"}`}
                        >
                          <i />
                          {company.status === "active" ? "Aktīvs" : "Neaktīvs"}
                        </span>
                        <ArrowRight className="result-arrow" size={18} />
                      </Link>
                    </li>
                  ))}
                </ul>
              </ScrollResults>
              {items.length >= 10000 && total > items.length && (
                <p className="source-note">
                  Precizē meklējumu, lai atrastu konkrētu uzņēmumu.
                </p>
              )}
            </div>
          ) : null}
        </>
      )}
    </div>
  );
}
