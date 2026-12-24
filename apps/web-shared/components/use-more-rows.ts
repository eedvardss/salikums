import { useRef, useState } from "react";

const maxOffset = 10000;

/**
 * Rows from a server-rendered first page that grow by `?offset=` requests,
 * one at a time, without duplicates.
 */
export function useMoreRows<Page, Item>({
  initial,
  url,
  pageOf,
  itemKey,
  errorMessage,
}: {
  initial: { items: Item[]; total: number; offset: number };
  url: (offset: number) => string;
  pageOf: (response: Page) => { items: Item[]; total: number };
  itemKey: (item: Item) => string;
  errorMessage: string;
}) {
  const [rows, setRows] = useState(() => ({
    items: initial.items,
    total: initial.total,
    nextOffset: initial.offset + initial.items.length,
  }));
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);
  const { items, total, nextOffset } = rows;

  async function loadMore() {
    const offset = nextOffset;
    if (pending.current || offset >= maxOffset || offset >= total) return;
    pending.current = true;
    setLoading(true);
    setError("");
    try {
      const response = await fetch(url(offset));
      if (!response.ok) throw new Error();
      const next = pageOf(await response.json());
      if (!next.items.length && next.total > offset) throw new Error();
      setRows((current) => {
        const seen = new Set(current.items.map(itemKey));
        return {
          items: [
            ...current.items,
            ...next.items.filter((item) => !seen.has(itemKey(item))),
          ],
          total: next.total,
          nextOffset: offset + next.items.length,
        };
      });
    } catch {
      setError(errorMessage);
    } finally {
      pending.current = false;
      setLoading(false);
    }
  }

  return {
    items,
    total,
    loading,
    error,
    loadMore,
    hasMore: nextOffset < total && nextOffset < maxOffset,
    /** More rows exist beyond the API's offset limit. */
    capped: nextOffset >= maxOffset && nextOffset < total,
  };
}
