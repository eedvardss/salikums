import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import type { DataPage, ProfessionalSummary } from "@shared/lib/professional";
import type { PersonSearchItem } from "@shared/lib/types";

export type DirectoryPerson = PersonSearchItem & {
  professional_match_count: number;
  professional_match_kinds: ProfessionalSummary["kind"][];
};
/** A company-register person, or a professional known only from a licence register. */
export type PersonSearchHit = DirectoryPerson | ProfessionalSummary;
type PersonSearchPage = DataPage<PersonSearchHit>;

const minimumQueryLength = 3;
const pageSize = 20;
/** Offsets the API accepts; later people need a more precise query. */
const maximumOffset = 10000;
const typingDelayMs = 250;
const noResults: PersonSearchPage = {
  items: [],
  total: 0,
  limit: pageSize,
  offset: 0,
};

const directoryUrl = (trimmedQuery: string) =>
  `/api/v1/person-directory?q=${encodeURIComponent(trimmedQuery)}&limit=${pageSize}`;

/** Drops the retired `scope` parameter along the way. */
function writeQueryToUrl(query: string) {
  const url = new URL(window.location.href);
  if (query) url.searchParams.set("q", query);
  else url.searchParams.delete("q");
  url.searchParams.delete("scope");
  window.history.replaceState(null, "", url);
}

/** The person directory: a debounced query kept in the URL, and its pages. */
export function usePersonSearch() {
  const params = useSearchParams();
  const [query, setQuery] = useState(params.get("q") || "");
  const [result, setResult] = useState(noResults);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const request = useRef<AbortController | null>(null);
  const morePending = useRef(false);
  const nextOffset = useRef(0);

  useEffect(() => {
    setQuery(params.get("q") || "");
  }, [params]);

  useEffect(() => {
    const trimmed = query.trim();
    const controller = new AbortController();
    request.current?.abort();
    request.current = controller;
    morePending.current = false;
    nextOffset.current = 0;
    setLoadingMore(false);
    setError("");
    setResult(noResults);
    setSearched(false);
    setLoading(trimmed.length >= minimumQueryLength);
    const timer = setTimeout(async () => {
      writeQueryToUrl(query);
      if (trimmed.length < minimumQueryLength) return;
      try {
        const response = await fetch(directoryUrl(trimmed), {
          signal: controller.signal,
        });
        if (!response.ok) throw new Error();
        const page: PersonSearchPage = await response.json();
        if (controller.signal.aborted) return;
        if (page.items.length === 0 && page.total > 0) throw new Error();
        nextOffset.current = page.offset + page.items.length;
        setResult(page);
        setSearched(true);
      } catch {
        if (!controller.signal.aborted)
          setError("Meklēšana šobrīd nav pieejama. Mēģini vēlreiz.");
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }, typingDelayMs);
    return () => {
      clearTimeout(timer);
      controller.abort();
      request.current?.abort();
    };
  }, [query, attempt]);

  async function loadMore() {
    const offset = nextOffset.current;
    if (
      morePending.current ||
      loading ||
      offset >= maximumOffset ||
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
        `${directoryUrl(query.trim())}&offset=${offset}`,
        { signal: controller.signal },
      );
      if (!response.ok) throw new Error();
      const page: PersonSearchPage = await response.json();
      if (controller.signal.aborted) return;
      if (page.items.length === 0 && page.total > offset) throw new Error();
      nextOffset.current = offset + page.items.length;
      setResult((current) => ({
        ...page,
        items: appendNewPeople(current.items, page.items),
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

  /** Stops the running request at once, before the typing pause ends. */
  function changeQuery(next: string) {
    request.current?.abort();
    setQuery(next);
  }

  /** "Meklē personas…", "42 rezultāti" or how much more to type. */
  function statusText() {
    if (loading) return "Meklē personas…";
    if (searched)
      return `${result.total.toLocaleString("lv-LV")} ${result.total === 1 ? "rezultāts" : "rezultāti"}`;
    const typed = query.trim().length;
    return typed > 0 && typed < minimumQueryLength
      ? "Ievadi vismaz 3 rakstzīmes."
      : "";
  }

  const remaining = result.total > nextOffset.current;
  return {
    query,
    changeQuery,
    result,
    loading,
    loadingMore,
    /** The shown result answers the current query. */
    searched,
    status: statusText(),
    error,
    retry: () => setAttempt((value) => value + 1),
    loadMore,
    hasMore: remaining && nextOffset.current < maximumOffset,
    /** More people exist beyond the API's offset limit. */
    capped: remaining && nextOffset.current >= maximumOffset,
  };
}

const appendNewPeople = (shown: PersonSearchHit[], next: PersonSearchHit[]) => [
  ...shown,
  ...next.filter(
    (person) =>
      !shown.some((existing) => existing.reference === person.reference),
  ),
];
