"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowRight, Search, X, LoaderCircle, UserRound } from "lucide-react";
import type { PersonSearchItem } from "@/lib/types";
import { useSearchExample } from "./search-example";
import ScrollResults from "./scroll-results";
import {
  professionalKinds,
  professionalIdLabel,
  type ProfessionalSummary,
  type DataPage,
} from "@/lib/professional";

const labels = {
  officers: "Amatpersona",
  members: "Dalībnieks",
  stockholders: "Akcionārs",
  beneficial_owners: "Patiesais labuma guvējs",
};
type DirectoryPerson = PersonSearchItem & {
  professional_match_count: number;
  professional_match_kinds: ProfessionalSummary["kind"][];
};
type SearchResult = DataPage<DirectoryPerson | ProfessionalSummary>;
const empty: SearchResult = { items: [], total: 0, limit: 20, offset: 0 };
const personExamples = ["Jānis Paraudziņš", "Uzvārds Vārds", "Anna Testiņa"];

export default function PersonSearch() {
  const params = useSearchParams();
  const [query, setQuery] = useState(params.get("q") || "");
  const [result, setResult] = useState(empty);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [focused, setFocused] = useState(false);
  const example = useSearchExample(!query && !focused, personExamples);
  const input = useRef<HTMLInputElement>(null);
  const request = useRef<AbortController | null>(null);
  const morePending = useRef(false);
  const nextOffset = useRef(0);

  useEffect(() => {
    setQuery(params.get("q") || "");
  }, [params]);

  useEffect(() => {
    const q = query.trim();
    const controller = new AbortController();
    request.current?.abort();
    request.current = controller;
    morePending.current = false;
    nextOffset.current = 0;
    setLoadingMore(false);
    setError("");
    setResult(empty);
    setSearched(false);
    setLoading(q.length >= 3);
    const timer = setTimeout(async () => {
      const url = new URL(window.location.href);
      if (query) url.searchParams.set("q", query);
      else url.searchParams.delete("q");
      url.searchParams.delete("scope");
      window.history.replaceState(null, "", url);
      if (q.length < 3) return;
      try {
        const response = await fetch(
          `/api/v1/person-directory?q=${encodeURIComponent(q)}&limit=20`,
          { signal: controller.signal },
        );
        if (!response.ok) throw new Error();
        const data: SearchResult = await response.json();
        if (controller.signal.aborted) return;
        if (data.items.length === 0 && data.total > 0) throw new Error();
        nextOffset.current = data.offset + data.items.length;
        setResult(data);
        setSearched(true);
      } catch {
        if (!controller.signal.aborted)
          setError("Meklēšana šobrīd nav pieejama. Mēģini vēlreiz.");
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
      request.current?.abort();
    };
  }, [query, retry]);

  async function loadMore() {
    const offset = nextOffset.current;
    if (
      morePending.current ||
      loading ||
      offset >= 10000 ||
      offset >= result.total
    )
      return;
    morePending.current = true;
    const controller = new AbortController();
    request.current = controller;
    setLoadingMore(true);
    setError("");
    try {
      const response = await fetch(
        `/api/v1/person-directory?q=${encodeURIComponent(query.trim())}&limit=20&offset=${offset}`,
        { signal: controller.signal },
      );
      if (!response.ok) throw new Error();
      const next: SearchResult = await response.json();
      if (controller.signal.aborted) return;
      if (next.items.length === 0 && next.total > offset) throw new Error();
      nextOffset.current = offset + next.items.length;
      setResult((current) => ({
        ...next,
        items: [
          ...current.items,
          ...next.items.filter(
            (item) =>
              !current.items.some(
                (existing) => existing.reference === item.reference,
              ),
          ),
        ],
      }));
    } catch {
      if (!controller.signal.aborted)
        setError("Neizdevās ielādēt nākamos rezultātus.");
    } finally {
      if (!controller.signal.aborted) {
        setLoadingMore(false);
        morePending.current = false;
      }
    }
  }

  return (
    <div className="search-area person-search">
      <form
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          input.current?.focus();
          if (error) setRetry((value) => value + 1);
        }}
      >
        <label htmlFor="person-search" className="sr-only">
          Meklēt personu pēc vārda un uzvārda
        </label>
        <div
          className="search-box"
          onFocusCapture={() => setFocused(true)}
          onBlurCapture={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget))
              setFocused(false);
          }}
        >
          <Search size={21} strokeWidth={1.7} />
          <div className="search-input-wrap">
            <input
              id="person-search"
              ref={input}
              value={query}
              maxLength={200}
              onChange={(event) => {
                request.current?.abort();
                setQuery(event.target.value);
              }}
              placeholder={example === null ? "Vārds un uzvārds" : ""}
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
                request.current?.abort();
                setQuery("");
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
      <div className="search-meta" aria-live="polite">
        {loading
          ? "Meklē personas…"
          : searched
            ? `${result.total.toLocaleString("lv-LV")} ${result.total === 1 ? "rezultāts" : "rezultāti"}${result.total > result.items.length ? ` · parādīti ${result.items.length}` : ""}`
            : query.trim() && query.trim().length < 3
              ? "Ievadi vismaz 3 rakstzīmes."
              : null}
      </div>
      {error && result.items.length === 0 && (
        <div className="search-message" role="alert">
          <p>{error}</p>
          <button
            className="text-button"
            onClick={() =>
              result.items.length ? loadMore() : setRetry((value) => value + 1)
            }
          >
            Mēģināt vēlreiz
          </button>
        </div>
      )}
      {searched && !loading && result.items.length === 0 && (
        <div className="search-message">
          <UserRound size={24} />
          <h2>Persona nav atrasta</h2>
          <p>Pārbaudi rakstību vai meklē tikai pēc uzvārda.</p>
        </div>
      )}
      {result.items.length > 0 && (
        <div className="search-results">
          <ScrollResults
            label="Personu meklēšanas rezultāti"
            hasMore={
              result.total > nextOffset.current && nextOffset.current < 10000
            }
            loading={loading || loadingMore}
            error={error}
            onLoadMore={loadMore}
            resetKey={query.trim()}
          >
            <ul>
              {result.items.map((person) => (
                <li key={person.reference}>
                  <Link
                    href={`/${"kind" in person ? "professional" : "person"}/${encodeURIComponent(person.reference)}?q=${encodeURIComponent(query)}`}
                  >
                    <div className="result-body">
                      <h2>{person.name}</h2>
                      <p className="person-result-roles">
                        {"kind" in person
                          ? professionalKinds[person.kind]
                          : person.role_kinds
                              .map((kind) => labels[kind])
                              .join(" · ")}
                      </p>
                      {!("kind" in person) &&
                        person.professional_match_count > 0 && (
                          <p
                            className="person-result-roles"
                            title="Sakritība pēc vārda un uzņēmuma; personas identitāte nav apstiprināta."
                          >
                            Saistīts ieraksts ·{" "}
                            {person.professional_match_kinds
                              .map((kind) => professionalKinds[kind])
                              .join(" · ")}
                          </p>
                        )}
                      <p className="person-result-companies">
                        {"kind" in person ? (
                          `${professionalIdLabel(person.kind)} ${person.source_id}`
                        ) : (
                          <>
                            {person.companies
                              .map((company) => company.name)
                              .join(" · ")}
                            {person.company_count > person.companies.length
                              ? ` · +${person.company_count - person.companies.length}`
                              : ""}
                          </>
                        )}
                      </p>
                    </div>
                    <span className="person-result-count">
                      {"kind" in person ? (
                        person.status
                      ) : (
                        <>
                          {person.company_count}{" "}
                          {person.company_count === 1 ? "uzņēmums" : "uzņēmumi"}
                        </>
                      )}
                    </span>
                    <ArrowRight className="result-arrow" size={18} />
                  </Link>
                </li>
              ))}
            </ul>
          </ScrollResults>
          {nextOffset.current >= 10000 && result.total > nextOffset.current && (
            <p className="source-note">
              Precizē meklējumu, lai atrastu personu.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
