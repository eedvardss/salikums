/**
 * Lookups over a loaded relationship network: who is linked to whom, how many
 * people each company has, and which paths touch a card. Identities come from
 * source node ids only, never from matching names.
 */
import type { OwnershipLayout } from "./network-layout";
import type { Network } from "./types";

type Node = Network["nodes"][number];
type Edge = Network["edges"][number];
type Path = OwnershipLayout["paths"][number];

export function nodeIndex(network: Network) {
  return new Map(network.nodes.map((n) => [n.id, n]));
}

export function nodeTypeCounts(network: Network) {
  return {
    companies: network.nodes.filter((n) => n.type === "company").length,
    people: network.nodes.filter((n) => n.type === "person").length,
  };
}

/** The set of distinct people linked to each node that has a person edge. */
export function personCountsByCompany(network: Network) {
  const counts = new Map<string, Set<string>>();
  const persons = new Set(
    network.nodes.filter((n) => n.type === "person").map((n) => n.id),
  );
  for (const edge of network.edges) {
    const person = persons.has(edge.source)
      ? edge.source
      : persons.has(edge.target)
        ? edge.target
        : null;
    if (!person) continue;
    const company = person === edge.source ? edge.target : edge.source;
    if (!counts.has(company)) counts.set(company, new Set());
    counts.get(company)!.add(person);
  }
  return counts;
}

export type Connection = { source: Node; target: Node; edges: Edge[] };

/** Edges grouped by their unordered endpoint pair, for the connection list,
 * with the first edge's endpoints. Edges to a node the response lacks are left out. */
export function connectionsByPair(edges: Edge[], nodes: Map<string, Node>) {
  const byPair = new Map<string, Connection>();
  for (const edge of edges) {
    const source = nodes.get(edge.source),
      target = nodes.get(edge.target);
    if (!source || !target) continue;
    const key = [edge.source, edge.target].sort().join("|");
    const group = byPair.get(key);
    if (group) group.edges.push(edge);
    else byPair.set(key, { source, target, edges: [edge] });
  }
  return byPair;
}

/** Other companies that share one of `personIds` with `selected`, mapped to
 * those shared people. These are corroborated shared source identities; both
 * ends are always nodes in `nodes`. */
export function sharedPeopleByCompany(
  network: Network,
  nodes: Map<string, Node>,
  selected: string | null,
  personIds: Iterable<string>,
) {
  const companies = new Map<string, Set<string>>();
  const people = new Set(personIds);
  for (const edge of network.edges) {
    const person = people.has(edge.source)
      ? edge.source
      : people.has(edge.target)
        ? edge.target
        : null;
    if (!person || !nodes.has(person)) continue;
    const company = person === edge.source ? edge.target : edge.source;
    if (company === selected || nodes.get(company)?.type !== "company")
      continue;
    if (!companies.has(company)) companies.set(company, new Set());
    companies.get(company)!.add(person);
  }
  return companies;
}

export function pathsTouching(paths: Path[], id: string | null) {
  return paths.filter((p) => p.source === id || p.target === id);
}

/** True when any record on the path is a person's role, not ownership. */
export function involvesPerson(records: Edge[], nodes: Map<string, Node>) {
  return records.some(
    (e) =>
      nodes.get(e.source)?.type === "person" ||
      nodes.get(e.target)?.type === "person",
  );
}

/** The depth each depth button asks for, or null while it is disabled. Both
 * step from the loaded level and wait while a level loads. */
export function depthSteps(
  network: Pick<Network, "depth" | "can_expand">,
  loading: boolean,
) {
  return {
    lower: !loading && network.depth > 1 ? network.depth - 1 : null,
    higher: !loading && network.can_expand ? network.depth + 1 : null,
  };
}

/** The profile page for a node, or null when the source gives no identifier. */
export function entityHref(node: Node) {
  return node.registration_number
    ? `/company/${node.registration_number}`
    : node.person_ref
      ? `/person/${encodeURIComponent(node.person_ref)}`
      : null;
}
