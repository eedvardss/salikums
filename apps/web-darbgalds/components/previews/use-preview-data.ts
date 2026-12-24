import { useEffect, useState } from "react";

/** A row's data is asked for only once the reader has paused on it. */
const pauseMs = 180;
const loaded = new Map<string, unknown>();

/**
 * The marked row's record. While the next one loads, the last one stays, so
 * walking down a list does not flash; `current` tells the two apart.
 */
export function usePreviewData<T>(url: string) {
  const [shown, setShown] = useState<{ url: string; data: T } | null>(() =>
    loaded.has(url) ? { url, data: loaded.get(url) as T } : null,
  );
  const [failed, setFailed] = useState("");
  useEffect(() => {
    setFailed("");
    if (loaded.has(url)) {
      setShown({ url, data: loaded.get(url) as T });
      return;
    }
    const abort = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const response = await fetch(url, { signal: abort.signal });
        if (!response.ok) throw new Error();
        const data = (await response.json()) as T;
        loaded.set(url, data);
        if (!abort.signal.aborted) setShown({ url, data });
      } catch {
        if (!abort.signal.aborted) setFailed(url);
      }
    }, pauseMs);
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [url]);
  return {
    data: shown?.data ?? null,
    current: shown?.url === url,
    failed: failed === url,
  };
}
