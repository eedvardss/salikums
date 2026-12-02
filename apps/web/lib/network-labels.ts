/**
 * Latvian display text for the relationship graph: counts, node titles, role
 * lists and control labels.
 */
import { plural, position } from "./format.ts";
import { companyLabel } from "./network-layout.ts";
import type { Network } from "./types";

type Node = Network["nodes"][number];
type Edge = Network["edges"][number];

/** Per-level caps of the relationships API (`MAX_NODES` / `MAX_EDGES` in
 * backend/atlas/companies/relationship_network.py); its response does not carry them. */
export const NETWORK_LIMITS = { nodes: 120, edges: 400 };

export const counted = (value: number, one: string, other: string) =>
  `${value} ${plural(value, one, other)}`;

export const personCount = (count: number) =>
  counted(count, "persona", "personas");

export const networkSummary = (counts: { companies: number; people: number }) =>
  `${counted(counts.companies, "uzņēmums", "uzņēmumi")} · ${personCount(counts.people)}`;

/** People keep their full name; companies drop the legal-form wrapper. */
export const nodeTitle = (node: Node) =>
  node.type === "person" ? node.label : companyLabel(node);

/** Every role on the records, in order, repeats included. */
export const roleList = (edges: Edge[]) =>
  edges.map((e) => position(e.label)).join(" · ");

/** Distinct roles on the records, in first-seen order. */
export const uniqueRoleList = (edges: Edge[]) =>
  [...new Set(edges.map((e) => position(e.label)))].join(" · ");

export const expandDepthTitle = (network: Network) =>
  network.can_expand
    ? "Pievienot nākamo saistību līmeni"
    : network.truncated
      ? "Sasniegts grafika apjoma ierobežojums"
      : "Šajā līmenī nav pieejama tālāka izvēršana";

/** Zoom as a percentage number, with decimals only when far zoomed out. */
export const zoomPercent = (zoom: number) =>
  zoom < 0.1
    ? (zoom * 100).toFixed(zoom < 0.01 ? 2 : 1)
    : String(Math.round(zoom * 100));
