import { useEffect, useRef, useState } from "react";
import type {
  IndustryComparison,
  IndustrySort,
} from "@shared/lib/industry-comparison";

export type IndustryQuery = {
  /** Undefined when the company has no comparable annual report. */
  year: number | undefined;
  /** The company's exact NACE class, or the wider division. */
  scope: string;
  sort: IndustrySort;
  direction: "asc" | "desc";
  /** Only companies with 50–200% of this company's turnover. */
  similar: boolean;
  offset: number;
};

/** Rows shown at most; past this the reader is asked to narrow the filters. */
const MAX_ROWS = 10000;

/**
 * The ranked list of a company's industry peers: the chosen year, filters and
 * order, and the rows loaded so far, which grow page by page.
 */
export function useIndustryComparison(id: string, latestYear?: number) {
  const [query, setQuery] = useState<IndustryQuery>({
    year: latestYear,
    scope: "class",
    sort: "turnover",
    direction: "desc",
    similar: false,
    offset: 0,
  });
  const [result, setResult] = useState<IndustryComparison | null>(null);
  const [resultKey, setResultKey] = useState("");
  const [resultScope, setResultScope] = useState("class");
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const panel = useRef<HTMLDivElement>(null);
  const [reservedPanel, setReservedPanel] = useState({ id, height: 0 });
  const { year, scope, sort, direction, similar, offset } = query;
  const queryKey = JSON.stringify([id, year, scope, sort, direction, similar]);
  // Keep the previous geometry during refresh, but never present its rows as
  // belonging to the newly selected year/filter (including failed requests).
  const stale = result !== null && resultKey !== queryKey;
  useEffect(() => {
    if (!year) {
      setBusy(false);
      return;
    }
    const abort = new AbortController();
    setBusy(true);
    setError("");
    const params = new URLSearchParams({
      year: String(year),
      scope,
      sort,
      direction,
      similar: similar ? "1" : "0",
      offset: String(offset),
    });
    fetch(`/api/v1/companies/${id}/competitors?${params}`, {
      signal: abort.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw Error("Neizdevās ielādēt uzņēmumus.");
        return response.json() as Promise<IndustryComparison>;
      })
      .then((data) => {
        if (offset > 0 && data.has_more && data.items.length === 0)
          throw Error("Nākamie uzņēmumi nav pieejami.");
        if (!abort.signal.aborted) {
          setResult((previous) => ({
            ...data,
            items:
              offset > 0 && previous
                ? [...previous.items, ...data.items]
                : data.items,
          }));
          setResultKey(queryKey);
          setResultScope(scope);
        }
      })
      .catch(() => {
        if (!abort.signal.aborted) setError("Salīdzinājumu neizdevās ielādēt.");
      })
      .finally(() => {
        if (!abort.signal.aborted) setBusy(false);
      });
    return () => abort.abort();
  }, [id, year, scope, sort, direction, similar, offset, retry, queryKey]);

  const change = (patch: Partial<IndustryQuery>) => {
    const unchanged = Object.entries(patch).every(
      ([key, value]) => query[key as keyof IndustryQuery] === value,
    );
    if (unchanged) return;
    // A smaller result must not shorten the document underneath the reader.
    // Reserve only the measured bounded panel; a new company starts naturally.
    const height = panel.current?.getBoundingClientRect().height || 0;
    if (height > 0) setReservedPanel({ id, height: Math.ceil(height) });
    setBusy(true);
    setQuery((previous) => ({ ...previous, ...patch, offset: 0 }));
  };

  const hasMore = !!result?.has_more && result.items.length <= MAX_ROWS;
  /** The next page, or the failed page once more. */
  const loadMore = () => {
    if (busy) return;
    setBusy(true);
    if (error) setRetry((value) => value + 1);
    else if (result && hasMore)
      setQuery((previous) => ({ ...previous, offset: result.items.length }));
  };

  return {
    query,
    /** Identifies the selection without its page. */
    queryKey,
    change,
    result,
    /** The scope the shown result was loaded for. */
    resultScope,
    stale,
    busy,
    error,
    hasMore: !stale && hasMore,
    /** More companies exist than the list may show. */
    capped: !stale && !!result?.has_more && result.items.length > MAX_ROWS,
    loadMore,
    panel,
    reservedHeight: reservedPanel.id === id ? reservedPanel.height : 0,
  };
}
