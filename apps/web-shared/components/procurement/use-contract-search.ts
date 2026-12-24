import { useCallback } from "react";
import { dayHeading, groupByDay } from "../../lib/days";
import {
  mergeDocumentRows,
  type ProcurementOccurrence,
} from "../../lib/procurement";
import { queryOffset, usePagedResults } from "../use-paged-results";
import { useUrlFilters } from "../use-url-filters";

export type ContractResults = {
  items: ProcurementOccurrence[];
  total: number;
  limit: number;
  offset: number;
  /** Null when the text was too short to search. */
  snapshot_at: string | null;
  source_url: string;
  coverage_note: string;
};

/** Which side of the contract the searched company was on. */
export const contractRoles = [
  { value: "all", label: "Abas puses" },
  { value: "buyer", label: "Pasūtītājs" },
  { value: "supplier", label: "Piegādātājs" },
];
const MAX_OFFSET = 100000;

/** The API answers shorter text with an empty page: it would match almost every contract. */
const MIN_QUERY_LENGTH = 3;

const noFilters = { q: "", role: "all", company: "", offset: 0 };
type ContractFilters = typeof noFilters;

function parseFilters(query: string): ContractFilters {
  const params = new URLSearchParams(query);
  const role = params.get("role") || "all";
  const company = params.get("company") || "";
  return {
    q: (params.get("q") || "").slice(0, 200),
    role: contractRoles.some((option) => option.value === role) ? role : "all",
    company: /^[0-9]{11}$/.test(company) ? company : "",
    offset: queryOffset(query, MAX_OFFSET),
  };
}
function serializeFilters(values: ContractFilters) {
  const params = new URLSearchParams();
  if (values.q.trim()) params.set("q", values.q.trim());
  if (values.company) params.set("company", values.company);
  if (values.role !== "all") params.set("role", values.role);
  if (values.offset) params.set("offset", String(values.offset));
  return params.toString();
}

/** /procurement: published contract documents, latest first. */
export function useContractSearch() {
  const { selection, q, pending, edit, apply, reset } = useUrlFilters({
    path: "/procurement",
    parse: parseFilters,
    // Changing any filter starts the results from the first record again.
    serialize: (values) => serializeFilters({ ...values, offset: 0 }),
  });
  const { role, company, offset } = selection;
  const query = serializeFilters(selection);
  const paged = usePagedResults<ContractResults>({
    endpoint: "/api/v1/procurement",
    query,
    startOffset: offset,
    maxOffset: MAX_OFFSET,
    errorMessage: "Iepirkumu dati šobrīd nav pieejami.",
  });
  const { data } = paged;
  const loadMore = useCallback(() => {
    if (!pending) paged.loadMore();
  }, [pending, paged.loadMore]);
  const rows = data ? mergeDocumentRows(data.items) : [];
  const length = selection.q.trim().length;
  return {
    /** The search text being typed. */
    q,
    role,
    /** Registration number the documents are narrowed to. */
    company,
    companyName: data?.items.find(
      (item) => item.company.registration_number === company,
    )?.company.name,
    offset,
    query,
    edit,
    apply,
    /** Undefined when nothing is chosen. */
    clear: q || company || role !== "all" ? () => reset(noFilters) : undefined,
    data,
    rows,
    days: groupByDay(rows, (item) => item.published_on).map((group, index) => ({
      key: `${group.day}-${index}`,
      heading: group.day
        ? dayHeading(group.day)
        : "Publicēšanas datums nav norādīts",
      aside: group.day ? "publicēts" : null,
      items: group.items,
    })),
    /** Set when the text is too short for the API to search by. */
    tooShort:
      length > 0 && length < MIN_QUERY_LENGTH
        ? `Ievadi vismaz ${MIN_QUERY_LENGTH} rakstzīmes.`
        : null,
    loading: paged.busy,
    error: paged.error,
    stale: paged.stale,
    capped: paged.capped,
    hasMore: !pending && paged.hasMore,
    loadMore,
  };
}
