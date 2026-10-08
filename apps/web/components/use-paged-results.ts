import { useCallback, useEffect, useRef, useState } from "react";

type Page<Item> = {
  items: Item[];
  total: number;
  offset: number;
  limit: number;
  /** Endpoints without it are paged by `total`. */
  has_more?: boolean;
};

const pageHasMore = <Item>(page: Page<Item>) =>
  page.has_more ?? page.offset + page.limit < page.total;

/** The `offset` a shared link starts from, clamped to the API's limit. */
export function queryOffset(query: string, maxOffset: number) {
  const value = Number(new URLSearchParams(query).get("offset") || 0);
  return Number.isInteger(value) ? Math.max(0, Math.min(maxOffset, value)) : 0;
}

/** A failure with its own user-facing message. */
class PageError extends Error {}

/**
 * Offset-paged results for one filter selection (`query`, a URL query string):
 * cancels superseded requests, appends later pages without duplicate ids and
 * reports a selection as `stale` until its first page has arrived.
 */
export function usePagedResults<Result extends Page<Record<string, unknown>>>({
  endpoint,
  query,
  errorMessage,
  invalidQueryMessage = errorMessage,
  nextPageErrorMessage = errorMessage,
  maxOffset,
  limit = 20,
  startOffset = 0,
  itemKey = "id",
}: {
  endpoint: string;
  query: string;
  errorMessage: string;
  /** Shown when the API rejects the filters (HTTP 422). */
  invalidQueryMessage?: string;
  /** Shown for an empty later page while the source reports more rows. */
  nextPageErrorMessage?: string;
  maxOffset: number;
  limit?: number;
  startOffset?: number;
  /** The field that identifies an item across pages. */
  itemKey?: string;
}) {
  const [data, setData] = useState<Result | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [resolvedQuery, setResolvedQuery] = useState<string | null>(null);
  const request = useRef<AbortController | null>(null);
  const inFlight = useRef(false);

  const loadPage = useCallback(
    async (offset: number, append: boolean) => {
      if (inFlight.current) return;
      const abort = new AbortController();
      request.current = abort;
      inFlight.current = true;
      setBusy(true);
      setError("");
      const pageQuery = new URLSearchParams(query);
      pageQuery.set("limit", String(limit));
      pageQuery.set("offset", String(offset));
      try {
        const response = await fetch(`${endpoint}?${pageQuery}`, {
          signal: abort.signal,
        });
        if (!response.ok)
          throw new PageError(
            response.status === 422 ? invalidQueryMessage : errorMessage,
          );
        const page: Result = await response.json();
        if (abort.signal.aborted || request.current !== abort) return;
        if (
          append &&
          !page.items.length &&
          (page.has_more ?? offset < page.total)
        )
          throw new PageError(nextPageErrorMessage);
        setData((previous) => {
          const items = append && previous ? [...previous.items] : [];
          const seen = new Set(items.map((item) => item[itemKey]));
          for (const item of page.items) {
            if (!seen.has(item[itemKey])) {
              items.push(item);
              seen.add(item[itemKey]);
            }
          }
          return { ...page, items };
        });
        setResolvedQuery(query);
      } catch (e) {
        if (!abort.signal.aborted && request.current === abort)
          setError(e instanceof PageError ? e.message : errorMessage);
      } finally {
        if (!abort.signal.aborted && request.current === abort) {
          inFlight.current = false;
          setBusy(false);
        }
      }
    },
    [
      endpoint,
      query,
      limit,
      itemKey,
      errorMessage,
      invalidQueryMessage,
      nextPageErrorMessage,
    ],
  );

  useEffect(() => {
    setResolvedQuery(null);
    void loadPage(startOffset, false);
    return () => {
      request.current?.abort();
      inFlight.current = false;
    };
  }, [loadPage, startOffset]);

  const stale = resolvedQuery !== query;
  const nextOffset = data ? data.offset + data.limit : 0;
  const remaining =
    !stale && !!data && data.items.length > 0 && pageHasMore(data);
  const hasMore = remaining && nextOffset <= maxOffset;

  const loadMore = useCallback(() => {
    if (inFlight.current || !(error || hasMore)) return;
    const append = !stale && !!data;
    void loadPage(append ? nextOffset : startOffset, append);
  }, [error, hasMore, stale, data, loadPage, nextOffset, startOffset]);

  return {
    data,
    busy,
    error,
    stale,
    hasMore,
    /** More rows exist beyond the API's offset limit. */
    capped: remaining && nextOffset > maxOffset,
    loadMore,
  };
}
