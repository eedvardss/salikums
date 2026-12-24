import { useEffect } from "react";
import { useSearchParams } from "next/navigation";
import {
  type RankingFilters,
  parseRankingQuery,
  rankingQuery,
} from "../../lib/rankings";
import { useRankingOptions, useRankingResult } from "./use-company-rankings";

// Native history keeps focus and scroll stable and synchronizes useSearchParams.
const showInUrl = (query: string) =>
  window.history.replaceState(null, "", "/top" + (query ? "?" + query : ""));

/** /top: the cohort kept in the URL, the filter choices and the ranking itself. */
export function useRankingsPage() {
  const rawQuery = useSearchParams().toString();
  const filters = parseRankingQuery(rawQuery);
  const query = rankingQuery(filters);
  useEffect(() => {
    // Malformed or default-valued links are rewritten to their canonical form.
    if (rawQuery !== query) showInUrl(query);
  }, [rawQuery, query]);
  const {
    options,
    error: optionsError,
    retry: retryOptions,
  } = useRankingOptions();
  const result = useRankingResult(query);
  const { latest } = result;

  function update(changes: Partial<RankingFilters>) {
    const next = rankingQuery({ ...filters, ...changes });
    if (next !== query) showInUrl(next);
  }

  /** The chosen metric, once its details are known. */
  const metric =
    options?.metrics.find((option) => option.key === filters.metric) ??
    (latest?.metric.key === filters.metric ? latest.metric : null);
  return {
    ...result,
    filters,
    query,
    options,
    optionsError,
    retryOptions,
    metric,
    metricOptions: (options?.metrics ?? (metric ? [metric] : [])).map(
      ({ key, label }) => ({ value: key, label }),
    ),
    // The API picks the year when none is chosen.
    year: filters.year || String(latest?.year ?? options?.default_year ?? ""),
    yearOptions: (metric?.years ?? options?.years ?? []).map((year) => ({
      value: String(year),
      label: String(year),
    })),
    update,
    chooseYear: (year: string) =>
      update({ year: year === String(options?.default_year) ? "" : year }),
    /** Industry codes are typed with dots, but kept without them. */
    chooseIndustry: (code: string) =>
      update({ industry: code.replaceAll(".", "") }),
    /** Back to the default cohort; undefined when it is already shown. */
    clear: query ? () => showInUrl("") : undefined,
  };
}
