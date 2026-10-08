import { useEffect, useRef, useState } from "react";

type List = { items: Record<string, unknown>[]; total: number };
const maxOffset = 10000;

/** A failure with its own user-facing message. */
class ListError extends Error {}

/**
 * A resource at `url` whose list (`listOf`) grows by `?offset=` requests:
 * loads the first page, appends later pages without duplicates and, when the
 * first page failed, retries it from `loadMore`.
 */
export function useGrowingList<Data, Page extends List>({
  url,
  listOf,
  withList,
  itemKey,
  messages,
}: {
  url: string;
  listOf: (data: Data) => Page;
  withList: (data: Data, list: Page) => Data;
  itemKey: string;
  messages: {
    load: string;
    loadEmpty: string;
    loadMore: string;
    loadMoreEmpty: string;
  };
}) {
  const [data, setData] = useState<Data | null>(null);
  const [nextOffset, setNextOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const request = useRef<AbortController | null>(null);
  // Callers pass inline adapters; the latest ones are read when pages arrive.
  const adapters = useRef({ listOf, withList, messages });
  adapters.current = { listOf, withList, messages };

  async function fetchList(offset: number, controller: AbortController) {
    const { listOf, messages } = adapters.current;
    const first = offset === 0;
    const response = await fetch(first ? url : `${url}?offset=${offset}`, {
      signal: controller.signal,
    });
    if (!response.ok)
      throw new ListError(first ? messages.load : messages.loadMore);
    const result: Data = await response.json();
    if (controller.signal.aborted) return null;
    const list = listOf(result);
    if (!list.items.length && list.total > offset)
      throw new ListError(first ? messages.loadEmpty : messages.loadMoreEmpty);
    setNextOffset(offset + list.items.length);
    return result;
  }

  useEffect(() => {
    const controller = new AbortController();
    request.current?.abort();
    request.current = controller;
    setData(null);
    setNextOffset(0);
    setLoading(true);
    setError("");
    fetchList(0, controller)
      .then((result) => {
        if (result) setData(result);
      })
      .catch((reason) => {
        if (!controller.signal.aborted)
          setError(
            reason instanceof ListError
              ? reason.message
              : adapters.current.messages.load,
          );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          request.current = null;
          setLoading(false);
        }
      });
    return () => {
      controller.abort();
      request.current?.abort();
    };
    // fetchList reads the latest adapters through a ref.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url, attempt]);

  const total = data ? adapters.current.listOf(data).total : 0;

  async function loadMore() {
    if (!data) {
      setAttempt((value) => value + 1);
      return;
    }
    const offset = nextOffset;
    if (request.current || offset >= total || offset > maxOffset) return;
    const controller = new AbortController();
    request.current = controller;
    setLoading(true);
    setError("");
    try {
      const result = await fetchList(offset, controller);
      if (!result) return;
      const { listOf, withList } = adapters.current;
      setData((previous) => {
        if (!previous) return result;
        const next = listOf(result);
        const seen = new Set(listOf(previous).items.map((i) => i[itemKey]));
        return withList(previous, {
          ...next,
          items: [
            ...listOf(previous).items,
            ...next.items.filter((item) => !seen.has(item[itemKey])),
          ],
        });
      });
    } catch (reason) {
      if (!controller.signal.aborted)
        setError(
          reason instanceof ListError
            ? reason.message
            : adapters.current.messages.loadMore,
        );
    } finally {
      if (request.current === controller) {
        request.current = null;
        setLoading(false);
      }
    }
  }

  return {
    data,
    loading,
    error,
    loadMore,
    hasMore: !!data && nextOffset < total && nextOffset <= maxOffset,
    /** More rows exist beyond the API's offset limit. */
    capped: !!data && nextOffset > maxOffset && nextOffset < total,
  };
}
