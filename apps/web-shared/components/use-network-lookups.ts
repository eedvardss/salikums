/**
 * Lookups derived once per loaded network, layout or selection. Scrolling
 * re-renders the graph on every frame, so none of these may be rebuilt then.
 */
import { useMemo } from "react";
import type { Network } from "@shared/lib/types";
import {
  companyPeople,
  type OwnershipLayout,
} from "@shared/lib/network-layout";
import { pathBounds } from "@shared/lib/network-camera";
import {
  connectionsByPair,
  nodeIndex,
  nodeTypeCounts,
  personCountsByCompany,
  sharedPeopleByCompany,
} from "@shared/lib/network-graph";

export function useNetworkLookups(
  data: Network | null,
  layout: OwnershipLayout | null,
  selected: string | null,
) {
  const nodes = useMemo(
    () =>
      data ? nodeIndex(data) : new Map<string, Network["nodes"][number]>(),
    [data],
  );
  const personCounts = useMemo(
    () => (data ? personCountsByCompany(data) : new Map<string, Set<string>>()),
    [data],
  );
  const connections = useMemo(
    () => connectionsByPair(data?.edges || [], nodes),
    [data, nodes],
  );
  const counts = useMemo(
    () => (data ? nodeTypeCounts(data) : { companies: 0, people: 0 }),
    [data],
  );
  const bounds = useMemo(() => pathBounds(layout?.paths || []), [layout]);
  const people = useMemo(
    () => (data && selected ? companyPeople(data, selected) : []),
    [data, selected],
  );
  const shared = useMemo(
    () =>
      data
        ? sharedPeopleByCompany(
            data,
            nodes,
            selected,
            people.map((p) => p.node.id),
          )
        : new Map<string, Set<string>>(),
    [data, people, selected, nodes],
  );
  return { nodes, personCounts, connections, counts, bounds, people, shared };
}
