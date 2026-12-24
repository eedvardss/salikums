import type { FundingResults } from "../../lib/funding";
import { queryOffset, usePagedResults } from "../use-paged-results";

const maximumOffset = 10_000;

/** The projects a URL query asks for, a page at a time. */
export function useProjectResults(query: string) {
  const offset = queryOffset(query, maximumOffset);
  const paged = usePagedResults<FundingResults>({
    endpoint: "/api/v1/funding",
    query,
    startOffset: offset,
    maxOffset: maximumOffset,
    errorMessage: "Finansējuma dati šobrīd nav pieejami.",
  });
  return { ...paged, offset };
}
