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
  const results = useRef<HTMLDivElement>(null);
  const latestQuery = useRef(query);
  latestQuery.current = query;
  const [loadingMore, setLoadingMore] = useState(false);
  useEffect(() => {
    setQuery(params.get("q") || "");
  }, [params]);
  async function loadMore() {
    const requested = query;
    setLoadingMore(true);
    try {
      const response = await fetch(
        `/api/v1/companies?q=${encodeURIComponent(query.trim())}&limit=30&offset=${items.length}`,
      );
      if (!response.ok) throw new Error("Neizdevās ielādēt nākamos uzņēmumus.");
      const result = await response.json();
      if (latestQuery.current === requested) {
        setItems((current) => [...current, ...result.items]);
        setTotal(result.total);
      }
    } catch (e) {
      if (latestQuery.current === requested)
        setError(
          e instanceof Error ? e.message : "Neizdevās ielādēt rezultātus.",
        );
    } finally {
      setLoadingMore(false);
    }
  }
  useEffect(() => {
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
        setItems(data.items);
        results.current?.scrollTo({ top: 0, behavior: "instant" });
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
          {error ? (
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
              <div
                ref={results}
                className="search-results-scroll"
                role="region"
                aria-label="Meklēšanas rezultāti"
                tabIndex={0}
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
              </div>
              {total > items.length && items.length < 10000 && (
                <button
                  className="table-more"
                  onClick={loadMore}
                  disabled={loadingMore || loading}
                >
                  {loadingMore ? (
                    <>
                      <LoaderCircle size={15} className="spin" />
                      Ielādē…
                    </>
                  ) : (
                    `Rādīt vēl ${Math.min(30, total - items.length)} uzņēmumus`
                  )}
                </button>
              )}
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
