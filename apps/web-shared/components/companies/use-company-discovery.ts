import { useCallback } from "react";
import { useSearchParams } from "next/navigation";
import {
  type DiscoveredCompany,
  maximumDiscoveryOffset,
  supportedDiscoveryQuery,
} from "../../lib/discovery";
import { queryOffset, usePagedResults } from "../use-paged-results";
import { useDiscoveryExport } from "./discovery-export";
import { useDiscoveryFilters } from "./use-discovery-filters";
import { useDiscoveryOptions } from "./use-discovery-options";

type DiscoveryResults = {
  items: DiscoveredCompany[];
  total: number;
  year: number;
  limit: number;
  offset: number;
  snapshot_at: string;
};

/** /companies: the filters, the companies they find and the CSV of all of them. */
export function useCompanyDiscovery() {
  const rawQuery = useSearchParams().toString();
  const query = supportedDiscoveryQuery(rawQuery);
  const offset = queryOffset(query, maximumDiscoveryOffset);
  const paged = usePagedResults<DiscoveryResults>({
    endpoint: "/api/v1/discovery",
    query,
    startOffset: offset,
    limit: 25,
    maxOffset: maximumDiscoveryOffset,
    itemKey: "registration_number",
    errorMessage: "Neizdevās ielādēt uzņēmumus. Mēģini vēlreiz.",
    invalidQueryMessage: "Pārbaudi ievadītos filtrus un diapazonus.",
    nextPageErrorMessage:
      "Neizdevās ielādēt nākamos uzņēmumus. Mēģini vēlreiz.",
  });
  const { data, stale } = paged;
  const filters = useDiscoveryFilters(rawQuery, query);
  const {
    options,
    error: optionsError,
    retry: retryOptions,
  } = useDiscoveryOptions();

  const editing = filters.pending || filters.invalid;
  const total = !stale && data ? data.total : null;
  const exporter = useDiscoveryExport({
    query,
    total,
    limit: options?.export_limit,
    ready: !editing && total != null,
  });
  const loadMore = useCallback(() => {
    if (editing) return;
    if (optionsError) retryOptions();
    else paged.loadMore();
  }, [editing, optionsError, retryOptions, paged.loadMore]);

  return {
    query,
    offset,
    filters,
    options,
    exporter,
    data,
    stale,
    /** How many companies match; null while that is unknown. */
    total,
    loading: paged.busy,
    error: paged.error || optionsError,
    hasMore: !editing && paged.hasMore,
    capped: paged.capped,
    loadMore,
  };
}
