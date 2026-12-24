import { useEffect, useState } from "react";

/**
 * One JSON request per tab, with a retry; a failure carries `failure` as its
 * message. Data and errors belong to their URL: a new URL shows nothing until
 * its own response arrives, and replies to an earlier URL are ignored.
 */
export function useFetched<T>(url: string, failure: string) {
  const [data, setData] = useState<{ url: string; value: T } | null>(null);
  const [error, setError] = useState<{ url: string; message: string } | null>(
    null,
  );
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    fetch(url, { signal: abort.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error(failure);
        return (await response.json()) as T;
      })
      .then((value) => {
        if (!abort.signal.aborted) setData({ url, value });
      })
      .catch(() => {
        if (!abort.signal.aborted) setError({ url, message: failure });
      });
    return () => abort.abort();
  }, [url, failure, attempt]);
  return {
    data: data?.url === url ? data.value : null,
    error: error?.url === url ? error.message : "",
    retry: () => setAttempt((n) => n + 1),
  };
}
