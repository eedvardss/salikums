import type { ElkNode } from "elkjs/lib/elk-api";
import type { Network } from "@/lib/types";

type Node = Network["nodes"][number];
type Edge = Network["edges"][number];
export const CARD_WIDTH = 224;
export const CARD_HEIGHT = 88;
/** Tallest an expanded card can be. */
export const EXPANDED_CARD_MAX_HEIGHT = 340;
/** Canvas width below which a two-card graph is laid out top to bottom. */
const NARROW_CANVAS_WIDTH = 600;

type LayoutDirection = "DOWN" | "RIGHT";

/** ELK direction for `cards` cards in a canvas `availableWidth` wide. */
export function layoutDirection(
  availableWidth: number,
  cards: number,
): LayoutDirection {
  return availableWidth < NARROW_CANVAS_WIDTH && cards === 2 ? "DOWN" : "RIGHT";
}

/** Whether a layout still suits a canvas `availableWidth` wide; when the canvas
 * crosses the narrow width the graph has to be laid out again. */
export function layoutFitsWidth(
  layout: { direction: LayoutDirection; companies: unknown[] },
  availableWidth: number,
) {
  return (
    layout.direction ===
    layoutDirection(availableWidth, layout.companies.length)
  );
}

export function companyLabel(node: Node) {
  return node.label.match(/[“"]([^”"]+)[”"]/)?.[1] || node.label;
}

/** Only explicit membership/shareholder records establish ownership direction.
 * This does not assert majority ownership or control. Person links never rank companies. */
function isOwnership(edge: Edge, nodes: Map<string, Node>) {
  return (
    nodes.get(edge.source)?.type === "company" &&
    nodes.get(edge.target)?.type === "company" &&
    (edge.label === "Dalībnieks" || edge.label === "Akcionārs")
  );
}

export function expandedCardHeight(network: Network, id: string) {
  if (network.nodes.find((n) => n.id === id)?.type === "person") {
    const companies = new Set(
      network.edges
        .filter((e) => e.source === id || e.target === id)
        .map((e) => (e.source === id ? e.target : e.source)),
    );
    return Math.min(
      EXPANDED_CARD_MAX_HEIGHT,
      CARD_HEIGHT + 58 + companies.size * 52,
    );
  }
  const people = companyPeople(network, id).length;
  const nodes = new Map(network.nodes.map((n) => [n.id, n]));
  const relations = network.edges.filter(
    (e) => (e.source === id || e.target === id) && isOwnership(e, nodes),
  ).length;
  return Math.min(
    EXPANDED_CARD_MAX_HEIGHT,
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
  showPeople = false,
) {
  const { default: ELK } = await import("elkjs/lib/elk.bundled.js");
  const elk = new ELK();
  const nodes = new Map(network.nodes.map((n) => [n.id, n]));
  const companies = network.nodes
    .filter((n) => showPeople || n.type === "company")
    .sort((a, b) => a.id.localeCompare(b.id));
  const direction = layoutDirection(availableWidth, companies.length);
  const pairs = new Map<string, Edge[]>();
  const adjacent = new Map(companies.map((n) => [n.id, new Set<string>()]));
  for (const edge of [...network.edges].sort((a, b) =>
    a.id.localeCompare(b.id),
  )) {
    // An edge to a node the response does not include cannot be drawn.
    if (!adjacent.has(edge.source) || !adjacent.has(edge.target)) continue;
    if (
      !isOwnership(edge, nodes) &&
      !(
        showPeople &&
        (nodes.get(edge.source)?.type === "person" ||
          nodes.get(edge.target)?.type === "person")
      )
    )
      continue;
    const key = `${edge.source}|${edge.target}`;
    pairs.set(key, [...(pairs.get(key) || []), edge]);
    adjacent.get(edge.source)!.add(edge.target);
    adjacent.get(edge.target)!.add(edge.source);
  }
  // Large experimental networks use hop columns, avoiding an expensive global
  // crossing-minimization pass. Edges retain their actual direction and roles.
  if (companies.length > 500) {
    const depths = new Map<string, number>();
    const layers: string[][] = [];
    const starts = [root, ...companies.map((n) => n.id)];
    for (const start of starts) {
      if (depths.has(start) || !adjacent.has(start)) continue;
      depths.set(start, 0);
      const queue = [start];
      for (let index = 0; index < queue.length; index++) {
        const id = queue[index],
          depth = depths.get(id)!;
        (layers[depth] ||= []).push(id);
        for (const next of adjacent.get(id)!) {
          if (!depths.has(next)) {
            depths.set(next, depth + 1);
            queue.push(next);
          }
        }
      }
    }
    const coords = new Map<string, { x: number; y: number }>();
    let height = 180,
      left = 28;
    for (const layer of layers) {
      const columns = Math.max(1, Math.ceil(Math.sqrt(layer.length / 2)));
      const rowHeight =
        (expanded && layer.includes(expanded)
          ? expandedCardHeight(network, expanded)
          : CARD_HEIGHT) + 28;
      for (const [index, id] of layer.entries()) {
        coords.set(id, {
          x: left + (index % columns) * (CARD_WIDTH + 32),
          y: 28 + Math.floor(index / columns) * rowHeight,
        });
      }
      height = Math.max(
        height,
        56 + Math.ceil(layer.length / columns) * rowHeight,
      );
      left += columns * (CARD_WIDTH + 32) + 120;
    }
    const paths = [...pairs.entries()].map(([key, records]) => {
      const source = records[0].source,
        target = records[0].target;
      const a = coords.get(source)!,
        b = coords.get(target)!;
      const right = a.x <= b.x;
      const start = {
        x: a.x + (right ? CARD_WIDTH : 0),
        y: a.y + CARD_HEIGHT / 2,
      };
      const end = {
        x: b.x + (right ? 0 : CARD_WIDTH),
        y: b.y + CARD_HEIGHT / 2,
      };
      const middle =
        a.x === b.x ? a.x + CARD_WIDTH + 24 : (start.x + end.x) / 2;
      const points = [
        start,
        { x: middle, y: start.y },
        { x: middle, y: end.y },
        end,
      ];
      return {
        key,
        source,
        target,
        records,
        points,
        d: points.map((p, i) => `${i ? "L" : "M"}${p.x},${p.y}`).join(" "),
      };
    });
    return {
      coords,
      paths,
      sections: [],
      width: left,
      height,
      companies,
      direction,
    };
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
        "elk.direction": direction,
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
    direction,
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
