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
export type OwnershipLayout = {
  coords: Map<string, Point>;
  paths: OwnershipPath[];
  /** Headings above components that no ownership record joins to the root. */
  sections: { y: number; label: string }[];
  width: number;
  height: number;
  companies: Node[];
  direction: LayoutDirection;
};

type Point = { x: number; y: number };
type OwnershipPath = {
  key: string;
  source: string;
  target: string;
  d: string;
  records: Edge[];
  points: Point[];
};
/** The cards to place and the links drawn between them. */
type OwnershipGraph = {
  companies: Node[];
  /** Records by "source|target": one line is drawn per pair. */
  pairs: Map<string, Edge[]>;
  /** Linked node ids, in both directions. */
  adjacent: Map<string, Set<string>>;
};
type CardHeight = (id: string) => number;
type Placement = Pick<
  OwnershipLayout,
  "coords" | "paths" | "sections" | "width" | "height"
>;

/** Above this many cards a crossing-minimising layout takes too long. */
const MAX_ROUTED_CARDS = 500;
const MIN_CANVAS_HEIGHT = 180;
const MARGIN = 28;

/** ELK routes each ownership edge around cards and reserves lanes for long edges.
 * Disconnected ownership components stay separate, never joined by guessed ownership. */
export async function ownershipLayout(
  network: Network,
  root: string,
  availableWidth = Infinity,
  expanded: string | null = null,
  showPeople = false,
): Promise<OwnershipLayout> {
  const graph = ownershipGraph(network, showPeople);
  const { companies } = graph;
  const direction = layoutDirection(availableWidth, companies.length);
  const cardHeight: CardHeight = (id) =>
    id === expanded ? expandedCardHeight(network, id) : CARD_HEIGHT;
  const placement =
    companies.length > MAX_ROUTED_CARDS
      ? hopColumnPlacement(graph, root, cardHeight)
      : await routedPlacement(graph, root, direction, cardHeight);
  return { ...placement, companies, direction };
}

function ownershipGraph(network: Network, showPeople: boolean): OwnershipGraph {
  const nodes = new Map(network.nodes.map((n) => [n.id, n]));
  const companies = network.nodes
    .filter((n) => showPeople || n.type === "company")
    .sort((a, b) => a.id.localeCompare(b.id));
  const isPersonLink = (edge: Edge) =>
    nodes.get(edge.source)?.type === "person" ||
    nodes.get(edge.target)?.type === "person";
  const pairs = new Map<string, Edge[]>();
  const adjacent = new Map(companies.map((n) => [n.id, new Set<string>()]));
  const edges = [...network.edges].sort((a, b) => a.id.localeCompare(b.id));
  for (const edge of edges) {
    // An edge to a node the response does not include cannot be drawn.
    if (!adjacent.has(edge.source) || !adjacent.has(edge.target)) continue;
    if (!isOwnership(edge, nodes) && !(showPeople && isPersonLink(edge)))
      continue;
    const key = `${edge.source}|${edge.target}`;
    pairs.set(key, [...(pairs.get(key) || []), edge]);
    adjacent.get(edge.source)!.add(edge.target);
    adjacent.get(edge.target)!.add(edge.source);
  }
  return { companies, pairs, adjacent };
}

const pathLine = (points: Point[]) =>
  points.map((p, i) => `${i ? "L" : "M"}${p.x},${p.y}`).join(" ");

/** Large experimental networks use hop columns, avoiding an expensive global
 * crossing-minimization pass. Edges retain their actual direction and roles. */
function hopColumnPlacement(
  graph: OwnershipGraph,
  root: string,
  cardHeight: CardHeight,
): Placement {
  const coords = new Map<string, Point>();
  let height = MIN_CANVAS_HEIGHT;
  let left = MARGIN;
  for (const layer of hopLayers(graph, root)) {
    const columns = Math.max(1, Math.ceil(Math.sqrt(layer.length / 2)));
    // An open card makes every row of its layer as tall as itself.
    const rowHeight = Math.max(...layer.map(cardHeight)) + 28;
    for (const [index, id] of layer.entries()) {
      coords.set(id, {
        x: left + (index % columns) * (CARD_WIDTH + 32),
        y: MARGIN + Math.floor(index / columns) * rowHeight,
      });
    }
    height = Math.max(
      height,
      2 * MARGIN + Math.ceil(layer.length / columns) * rowHeight,
    );
    left += columns * (CARD_WIDTH + 32) + 120;
  }
  const paths = [...graph.pairs].map(([key, records]) => {
    const { source, target } = records[0];
    const points = elbowPoints(coords.get(source)!, coords.get(target)!);
    return { key, source, target, records, points, d: pathLine(points) };
  });
  return { coords, paths, sections: [], width: left, height };
}

/** Node ids by their distance from the root, then from each component left over. */
function hopLayers({ companies, adjacent }: OwnershipGraph, root: string) {
  const depths = new Map<string, number>();
  const layers: string[][] = [];
  for (const start of [root, ...companies.map((n) => n.id)]) {
    if (depths.has(start) || !adjacent.has(start)) continue;
    depths.set(start, 0);
    const queue = [start];
    // The queue grows while it is read: breadth first.
    for (const id of queue) {
      const depth = depths.get(id)!;
      (layers[depth] ||= []).push(id);
      for (const next of adjacent.get(id)!) {
        if (depths.has(next)) continue;
        depths.set(next, depth + 1);
        queue.push(next);
      }
    }
  }
  return layers;
}

/** A line with two right-angle turns between the facing sides of two cards. */
function elbowPoints(from: Point, to: Point): Point[] {
  const rightwards = from.x <= to.x;
  const start = {
    x: from.x + (rightwards ? CARD_WIDTH : 0),
    y: from.y + CARD_HEIGHT / 2,
  };
  const end = {
    x: to.x + (rightwards ? 0 : CARD_WIDTH),
    y: to.y + CARD_HEIGHT / 2,
  };
  const middle =
    from.x === to.x ? from.x + CARD_WIDTH + 24 : (start.x + end.x) / 2;
  return [start, { x: middle, y: start.y }, { x: middle, y: end.y }, end];
}

/** The connected parts of the graph, the root's first. */
function connectedComponents(
  { companies, adjacent }: OwnershipGraph,
  root: string,
) {
  const remaining = new Set(companies.map((n) => n.id));
  const components: string[][] = [];
  for (const start of [root, ...remaining]) {
    if (!remaining.delete(start)) continue;
    const component = [start];
    // The component grows while it is read.
    for (const id of component)
      for (const next of adjacent.get(id)!)
        if (remaining.delete(next)) component.push(next);
    components.push(component.sort());
  }
  return components;
}

const elkOptions = (direction: LayoutDirection) => ({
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
});

/** Lays out each component with ELK and stacks them top to bottom. */
async function routedPlacement(
  graph: OwnershipGraph,
  root: string,
  direction: LayoutDirection,
  cardHeight: CardHeight,
): Promise<Placement> {
  const { default: ELK } = await import("elkjs/lib/elk.bundled.js");
  const elk = new ELK();
  const { pairs } = graph;
  const coords = new Map<string, Point>();
  const paths: OwnershipPath[] = [];
  const sections: OwnershipLayout["sections"] = [];
  let top = 0;
  let width = 280;
  for (const [i, component] of connectedComponents(graph, root).entries()) {
    if (i === 1) {
      sections.push({ y: top + 8, label: "Caur personu vai citām saistībām" });
      top += 40;
    }
    const links = [...pairs].filter(([, records]) =>
      component.includes(records[0].source),
    );
    const result = await elk.layout<ElkNode>({
      id: "ownership",
      layoutOptions: elkOptions(direction),
      children: component.map((id) => ({
        id,
        width: CARD_WIDTH,
        height: cardHeight(id),
      })),
      edges: links.map(([key, records]) => ({
        id: key,
        sources: [records[0].source],
        targets: [records[0].target],
      })),
    });
    for (const n of result.children || [])
      coords.set(n.id, { x: n.x!, y: n.y! + top });
    for (const edge of result.edges || []) {
      const records = pairs.get(edge.id)!;
      const { source, target } = records[0];
      for (const section of edge.sections || []) {
        const points = [
          section.startPoint,
          ...(section.bendPoints || []),
          section.endPoint,
        ].map((p) => ({ x: p.x, y: p.y + top }));
        paths.push({
          key: edge.id,
          source,
          target,
          records,
          points,
          d: pathLine(points),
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
    height: Math.max(MIN_CANVAS_HEIGHT, top),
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
