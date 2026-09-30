import type { ElkNode } from "elkjs/lib/elk-api";
import type { Network } from "./types";

type Node = Network["nodes"][number];
type Edge = Network["edges"][number];
export const CARD_WIDTH = 224;
export const CARD_HEIGHT = 88;

export function companyLabel(node: Node) {
  return node.label.match(/[“"]([^”"]+)[”"]/)?.[1] || node.label;
}

/** Only explicit membership/shareholder records establish ownership direction.
 * This does not assert majority ownership or control. Person links never rank companies. */
export function isOwnership(edge: Edge, nodes: Map<string, Node>) {
  return (
    nodes.get(edge.source)?.type === "company" &&
    nodes.get(edge.target)?.type === "company" &&
    (edge.label === "Dalībnieks" || edge.label === "Akcionārs")
  );
}

export function expandedCardHeight(network: Network, id: string) {
  const people = companyPeople(network, id).length;
  const nodes = new Map(network.nodes.map((n) => [n.id, n]));
  const relations = network.edges.filter(
    (e) => (e.source === id || e.target === id) && isOwnership(e, nodes),
  ).length;
  return Math.min(
    340,
    CARD_HEIGHT +
      (nodes.get(id)?.registration_number ? 42 : 10) +
      relations * 52 +
      (people ? 24 + people * 46 : 0) +
      16,
  );
}
export type OwnershipLayout = Awaited<ReturnType<typeof ownershipLayout>>;

/** ELK routes each ownership edge around cards and reserves lanes for long edges.
 * Disconnected ownership components stay separate, never joined by guessed ownership. */
export async function ownershipLayout(
  network: Network,
  root: string,
  availableWidth = Infinity,
  expanded: string | null = null,
) {
  const { default: ELK } = await import("elkjs/lib/elk.bundled.js");
  const elk = new ELK();
  const nodes = new Map(network.nodes.map((n) => [n.id, n]));
  const companies = network.nodes
    .filter((n) => n.type === "company")
    .sort((a, b) => a.id.localeCompare(b.id));
  const pairs = new Map<string, Edge[]>();
  const adjacent = new Map(companies.map((n) => [n.id, new Set<string>()]));
  for (const edge of [...network.edges].sort((a, b) =>
    a.id.localeCompare(b.id),
  )) {
    if (!isOwnership(edge, nodes)) continue;
    const key = `${edge.source}|${edge.target}`;
    pairs.set(key, [...(pairs.get(key) || []), edge]);
    adjacent.get(edge.source)!.add(edge.target);
    adjacent.get(edge.target)!.add(edge.source);
  }
  const remaining = new Set(companies.map((n) => n.id));
  const components: string[][] = [];
  for (const start of [root, ...remaining]) {
    if (!remaining.delete(start)) continue;
    const component = [start];
    for (const id of component)
      for (const next of adjacent.get(id)!) {
        if (remaining.delete(next)) component.push(next);
      }
    components.push(component.sort());
  }
  const coords = new Map<string, { x: number; y: number }>();
  const paths: {
    key: string;
    source: string;
    target: string;
    d: string;
    records: Edge[];
    points: { x: number; y: number }[];
  }[] = [];
  const sections: { y: number; label: string }[] = [];
  let top = 0,
    width = 280;
  for (const [i, component] of components.entries()) {
    if (i === 1) {
      sections.push({ y: top + 8, label: "Caur personu vai citām saistībām" });
      top += 40;
    }
    const entries = [...pairs.entries()].filter(([, r]) =>
      component.includes(r[0].source),
    );
    const result = await elk.layout<ElkNode>({
      id: "ownership",
      layoutOptions: {
        "elk.algorithm": "layered",
        "elk.direction":
          availableWidth < 600 && companies.length === 2 ? "DOWN" : "RIGHT",
        "elk.edgeRouting": "ORTHOGONAL",
        "elk.padding": "[top=28,left=28,bottom=28,right=28]",
        "elk.spacing.nodeNode": "32",
        "elk.layered.spacing.nodeNodeBetweenLayers": "80",
        "elk.layered.spacing.edgeNodeBetweenLayers": "20",
        "elk.spacing.edgeNode": "20",
        "elk.spacing.edgeEdge": "14",
        "elk.layered.mergeEdges": "false",
        "elk.layered.nodePlacement.strategy": "NETWORK_SIMPLEX",
      },
      children: component.map((id) => ({
        id,
        width: CARD_WIDTH,
        height: id === expanded ? expandedCardHeight(network, id) : CARD_HEIGHT,
      })),
      edges: entries.map(([key, r]) => ({
        id: key,
        sources: [r[0].source],
        targets: [r[0].target],
      })),
    });
    for (const n of result.children || [])
      coords.set(n.id, { x: n.x!, y: n.y! + top });
    for (const edge of result.edges || []) {
      const records = pairs.get(edge.id)!;
      for (const section of edge.sections || []) {
        const points = [
          section.startPoint,
          ...(section.bendPoints || []),
          section.endPoint,
        ].map((p) => ({ x: p.x, y: p.y + top }));
        paths.push({
          key: edge.id,
          source: records[0].source,
          target: records[0].target,
          records,
          points,
          d: points.map((p, i) => `${i ? "L" : "M"}${p.x},${p.y}`).join(" "),
        });
      }
    }
    width = Math.max(width, result.width!);
    top += result.height! + 24;
  }
  return {
    coords,
    paths,
    sections,
    width,
    height: Math.max(180, top),
    companies,
  };
}

/** Unique people remain source-resolved; names are never used as identities. */
export function companyPeople(network: Network, companyId: string) {
  const nodes = new Map(network.nodes.map((node) => [node.id, node]));
  const people = new Map<string, { node: Node; edges: Edge[] }>();
  network.edges.forEach((edge) => {
    const other =
      edge.source === companyId
        ? edge.target
        : edge.target === companyId
          ? edge.source
          : null;
    const node = other ? nodes.get(other) : null;
    if (node?.type !== "person") return;
    const item = people.get(node.id) || { node, edges: [] };
    item.edges.push(edge);
    people.set(node.id, item);
  });
  return [...people.values()].sort((a, b) =>
    a.node.label.localeCompare(b.node.label, "lv"),
  );
}
