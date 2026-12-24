import { useEffect, useRef, useState } from "react";
import type { AwardItem, Awards } from "@shared/lib/procurement-extras";
import { useFetched } from "@design/company-tab-ui";

const AWARDS_PAGE = 10;
const FAILURE = "IUB līgumu paziņojumus neizdevās ielādēt.";

/**
 * The company's IUB awards, one page of ten at a time: the first page loads with
 * the tab, `loadMore` appends the next one. A page still loading when the
 * company changes is abandoned, so it never joins the next company's list.
 */
export function useAwardPages(company: string) {
  const first = useFetched<Awards>(
    `/api/v1/companies/${company}/procurement-awards?limit=${AWARDS_PAGE}&offset=0`,
    FAILURE,
  );
  const [more, setMore] = useState<AwardItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [moreError, setMoreError] = useState("");
  const request = useRef<AbortController | null>(null);
  useEffect(() => {
    setMore([]);
    setBusy(false);
    setMoreError("");
    return () => {
      request.current?.abort();
      request.current = null;
    };
  }, [company]);
  const awards = first.data;
  const items = awards ? [...awards.items, ...more] : [];
  async function loadMore() {
    request.current?.abort();
    const abort = new AbortController();
    request.current = abort;
    setBusy(true);
    setMoreError("");
    try {
      const response = await fetch(
        `/api/v1/companies/${company}/procurement-awards?limit=${AWARDS_PAGE}&offset=${items.length}`,
        { signal: abort.signal },
      );
      if (!response.ok) throw new Error();
      const result = (await response.json()) as Awards;
      if (request.current === abort)
        setMore((current) => [...current, ...result.items]);
    } catch {
      if (request.current === abort) setMoreError(FAILURE);
    } finally {
      if (request.current === abort) {
        request.current = null;
        setBusy(false);
      }
    }
  }
  return {
    /** The first page's response: totals, summary, note and sources. */
    awards,
    items,
    busy,
    /** The first page failed. */
    error: first.error,
    retry: first.retry,
    /** A later page failed. */
    moreError,
    loadMore,
  };
}
