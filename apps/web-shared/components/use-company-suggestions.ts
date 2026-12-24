import { useEffect, useState } from "react";
import type { Company } from "@shared/lib/types";

/** Debounced company name/number lookup for pickers; idle below 2 characters. */
export function useCompanySuggestions(
  query: string,
  limit: number,
  enabled = true,
) {
  const [items, setItems] = useState<Company[]>([]);
  // True when nothing contained the query and these are the most similar names (a typo).
  const [similar, setSimilar] = useState(false);
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState(false);
  const [finished, setFinished] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    setItems([]);
    setSimilar(false);
    setFailed(false);
    setFinished(false);
    const q = query.trim();
    if (!enabled || q.length < 2) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    const timer = setTimeout(async () => {
      try {
        const response = await fetch(
          `/api/v1/companies?q=${encodeURIComponent(q)}&limit=${limit}`,
          { signal: controller.signal },
        );
        if (!response.ok) throw new Error();
        const data: { items: Company[]; match?: "exact" | "similar" } =
          await response.json();
        if (!controller.signal.aborted) {
          setItems(data.items);
          setSimilar(data.match === "similar");
          setFinished(true);
        }
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }, 200);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, limit, enabled, attempt]);
  return {
    items,
    similar,
    loading,
    failed,
    /** A lookup completed (possibly with no matches). */
    finished,
    retry: () => setAttempt((value) => value + 1),
  };
}
