import { useCallback } from "react";
import { dayHeading, groupByDay } from "../../lib/days";
import { number, plural } from "../../lib/format";
import type { TenderDue, TenderResults } from "../../lib/procurement";
import {
  areaChoices,
  dueChoices,
  valueChoices,
} from "../../lib/tender-choices";
import {
  dueWindows,
  noTenderFilters,
  parseTenderFilters,
  serializeTenderFilters,
  type TenderValueFilter,
} from "../../lib/tender-filters";
import { usePagedResults } from "../use-paged-results";
import { useUrlFilters } from "../use-url-filters";

const maximumOffset = 10_000;

/** /procurement/tenders: open EIS and IUB procedures, soonest deadline first. */
export function useOpenTenders() {
  const { selection, q, pending, edit, apply, reset } = useUrlFilters({
    path: "/procurement/tenders",
    parse: parseTenderFilters,
    serialize: serializeTenderFilters,
  });
  const query = serializeTenderFilters(selection);
  const paged = usePagedResults<TenderResults>({
    endpoint: "/api/v1/procurement/tenders",
    query,
    maxOffset: maximumOffset,
    errorMessage: "Atvērtos konkursus neizdevās ielādēt.",
  });
  const { data } = paged;
  const loadMore = useCallback(() => {
    if (!pending) paged.loadMore();
  }, [pending, paged.loadMore]);
  const today = data?.today || data?.as_of?.slice(0, 10) || "";
  const { day, due, cpv, value, buyer } = selection;
  const clear = () => reset(noTenderFilters);
  return {
    selection,
    query,
    /** The search text being typed. */
    q,
    /** It has not reached the URL yet. */
    pending,
    edit,
    apply,
    clear,
    /** Anything is typed or chosen. */
    filtered: !!q || !!query,
    dueChoice: {
      title: "Iesniegšanas termiņš",
      value: day ? "day" : due,
      options: dueChoices(data, day),
      onChange: (value: string) =>
        value !== "day" && apply({ due: value as TenderDue | "", day: "" }),
    },
    valueChoice: {
      title: "Paredzamā līgumcena",
      value,
      options: valueChoices(data),
      onChange: (value: string) =>
        apply({ value: value as TenderValueFilter | "" }),
    },
    areaChoice: {
      title: "CPV joma",
      value: cpv,
      options: areaChoices(data, cpv),
      onChange: (cpv: string) => apply({ cpv }),
    },
    buyerName:
      data?.buyer?.name ||
      data?.items.find((item) => item.buyer.registration_number === buyer)
        ?.buyer.name ||
      buyer,
    data,
    /** The deadline chart's data; null while there is nothing to draw. */
    chart:
      data?.available && today && data.days?.length
        ? {
            days: data.days,
            today,
            selected: day,
            range: due ? dueWindows[due] : null,
            onSelect: (day: string) => apply({ day, due: "" }),
          }
        : null,
    /** Tenders closing today or tomorrow, when no deadline is chosen. */
    closingSoon: !day && !due ? (data?.due_counts?.["1"] ?? 0) : 0,
    days: tendersByDay(data, today),
    coverageNote:
      data?.coverage_note ||
      "Atvērtie konkursi no EIS un IUB atvērtajiem datiem.",
    loading: paged.busy,
    error: paged.error,
    stale: paged.stale,
    capped: paged.capped,
    hasMore: !pending && paged.hasMore,
    loadMore,
  };
}

function tendersByDay(data: TenderResults | null, today: string) {
  const dayTotals = new Map(
    data?.days?.map(({ date, total }) => [date, total]),
  );
  return groupByDay(data?.items ?? [], (item) => item.deadline_date).map(
    ({ day, items }) => {
      // The whole day's total; only its loaded tenders are listed.
      const total = day ? dayTotals.get(day) : null;
      return {
        day,
        heading: day ? dayHeading(day, today) : "Bez termiņa",
        aside:
          total != null
            ? `${number(total)} ${plural(total, "konkurss", "konkursi")}`
            : null,
        items,
      };
    },
  );
}
