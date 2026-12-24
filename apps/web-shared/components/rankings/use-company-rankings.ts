import { useCallback, useEffect, useState } from "react";
import type {
  Municipality,
  RankingMetric,
  RankingResult,
} from "@shared/lib/rankings";
import type { IndustryOption } from "../industry-picker";

export type RankingOptions = {
  metrics: RankingMetric[];
  years: number[];
  default_year: number | null;
  industries: IndustryOption[];
  industry_classification: string;
  industry_source_url: string;
  municipalities: Municipality[];
  classification_years: number[];
  max_limit: number;
  snapshot_at: string;
};

/** The API's own explanation of a failed request, or the fallback. */
async function failureMessage(response: Response, fallback: string) {
  const body = await response.json().catch(() => null);
  const detail = (body as { detail?: unknown } | null)?.detail;
  return typeof detail === "string" && detail ? detail : fallback;
}

/** The choices offered by the ranking filters. */
export function useRankingOptions() {
  const [options, setOptions] = useState<RankingOptions | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setError("");
    fetch("/api/v1/rankings/options", { signal: abort.signal })
      .then(async (response) => {
        if (!response.ok)
          throw new Error(
            await failureMessage(
              response,
              "Neizdevās ielādēt filtrus. Mēģini vēlreiz.",
            ),
          );
        const loaded = await response.json();
        if (!abort.signal.aborted) setOptions(loaded);
      })
      .catch((reason) => {
        if (!abort.signal.aborted) setError(reason.message);
      });
    return () => abort.abort();
  }, [attempt]);
  const retry = useCallback(() => setAttempt((value) => value + 1), []);
  return { options, error, retry };
}

/** The ranking for one canonical query; the previous one stays while loading. */
export function useRankingResult(query: string) {
  const [latest, setLatest] = useState<RankingResult | null>(null);
  const [loadedQuery, setLoadedQuery] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setError("");
    fetch("/api/v1/rankings" + (query ? "?" + query : ""), {
      signal: abort.signal,
    })
      .then(async (response) => {
        if (!response.ok)
          throw new Error(
            await failureMessage(
              response,
              response.status === 422
                ? "Pārbaudi izvēlētos filtrus."
                : "Neizdevās ielādēt sarakstu. Mēģini vēlreiz.",
            ),
          );
        const loaded = (await response.json()) as RankingResult;
        if (abort.signal.aborted) return;
        setLatest(loaded);
        setLoadedQuery(query);
      })
      .catch((reason) => {
        if (!abort.signal.aborted)
          setError(
            // A network failure, whose own message is not for readers.
            reason instanceof TypeError
              ? "Neizdevās ielādēt sarakstu. Mēģini vēlreiz."
              : reason.message,
          );
      });
    return () => abort.abort();
  }, [query, attempt]);
  const retry = useCallback(() => setAttempt((value) => value + 1), []);
  return {
    /** The last loaded ranking, possibly of an earlier query. */
    latest,
    /** The ranking of exactly this query, once loaded. */
    current: loadedQuery === query ? latest : null,
    loading: loadedQuery !== query && !error,
    error,
    retry,
  };
}
