import { useCallback } from "react";
import { dayHeading, groupByDay } from "../../lib/days";
import {
  noPlanFilters,
  parsePlanFilters,
  type PlanResults,
  serializePlanFilters,
} from "../../lib/plans";
import { usePagedResults } from "../use-paged-results";
import { useUrlFilters } from "../use-url-filters";

const maximumOffset = 10_000;

/** /projects/opportunities: the plan entries the filters find, by planned day. */
export function usePlannedProcurements() {
  const { selection, q, pending, edit, apply, reset } = useUrlFilters({
    path: "/projects/opportunities",
    parse: parsePlanFilters,
    serialize: serializePlanFilters,
  });
  const query = serializePlanFilters(selection);
  const paged = usePagedResults<PlanResults>({
    endpoint: "/api/v1/opportunities",
    query,
    maxOffset: maximumOffset,
    errorMessage: "Neizdevās ielādēt iepirkumu plānu.",
  });
  const { data } = paged;
  const loadMore = useCallback(() => {
    if (!pending) paged.loadMore();
  }, [pending, paged.loadMore]);
  const today = data?.as_of?.slice(0, 10);
  return {
    selection,
    query,
    /** The search text being typed. */
    q,
    /** It has not reached the URL yet. */
    pending,
    edit,
    apply,
    /** Undefined when nothing is typed or chosen. */
    clear: q || query ? () => reset(noPlanFilters) : undefined,
    data,
    days: groupByDay(data?.items ?? [], (item) => item.planned_on).map(
      ({ day, items }, index) => ({
        key: `${day}-${index}`,
        heading: day ? dayHeading(day, today) : "Bez plānotā datuma",
        aside: day ? "plānots izsludināt" : null,
        items,
      }),
    ),
    coverageNote:
      data?.coverage_note ||
      "Šeit ir plānotie iepirkumi, nevis pārbaudīti atvērti konkursi. Plānā nav iepirkuma budžeta.",
    loading: paged.busy,
    error: paged.error,
    stale: paged.stale,
    capped: paged.capped,
    hasMore: !pending && paged.hasMore,
    loadMore,
  };
}
