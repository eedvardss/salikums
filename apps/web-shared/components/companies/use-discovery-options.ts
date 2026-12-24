import { useCallback, useEffect, useState } from "react";
import type { IndustryOption } from "../industry-picker";

export type DiscoveryOptions = {
  years: number[];
  default_year: number | null;
  industries: IndustryOption[];
  industry_classification: string;
  industry_source_url: string;
  places: { municipality: string; count: number }[];
  /** Official register flags (VID, PTAC, UR lists); available once imported. */
  flags?: { value: string; label: string; available: boolean }[];
  snapshot_at: string;
  export_limit?: number;
};

/** The choices offered by the discovery filters. */
export function useDiscoveryOptions() {
  const [options, setOptions] = useState<DiscoveryOptions | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setError("");
    fetch("/api/v1/discovery/options", { signal: abort.signal })
      .then(async (response) => {
        if (!response.ok)
          throw new Error("Neizdevās ielādēt filtrus. Mēģini vēlreiz.");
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
