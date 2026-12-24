import { date } from "../../lib/format";
import type { IndicatorPage } from "../../lib/public-money";
import { useGrowingList } from "../use-growing-list";

/** What a project promised and what it has reached, as published. */
export function useProjectIndicators(project: string) {
  const { data, ...list } = useGrowingList({
    url: `/api/v1/funding/${project}/indicators`,
    listOf: (page: IndicatorPage) => page,
    withList: (page, list) => ({ ...page, ...list }),
    itemKey: "id",
    messages: {
      load: "Projekta rādītājus neizdevās ielādēt.",
      loadEmpty: "Projekta rādītāju ieraksti nav pieejami.",
      loadMore: "Nākamos projekta rādītājus neizdevās ielādēt.",
      loadMoreEmpty: "Nākamie rādītāju ieraksti nav pieejami.",
    },
  });
  const items = data?.items ?? [];
  const none = !list.loading && !list.error && !(data?.available && data.total);
  return {
    ...list,
    items,
    /** The source has no indicators for this project. */
    none,
    sourceUrl: items[0]?.source_url,
    note: items.length
      ? `CFLA publicētās vērtības; tās nav neatkarīgs ietekmes novērtējums. Kopija ${date(items[0].snapshot_at)}${
          items.every((item) => !item.achieved_published)
            ? " Šis avots publicē tikai plānotās vērtības."
            : ""
        }`
      : null,
  };
}
