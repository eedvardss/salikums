import type { ReactNode } from "react";
import { Info } from "lucide-react";

/** The relationship graph's class names, styled in app/styles/relationships.css. */
export const classes = {
  controls: "network-toolbar",
  group: "network-depth",
  camera: "network-camera",
  scale: "network-scale",
  count: "network-count",
  notice: "network-limit",
  error: "network-error",
  canvas: "network-container ownership-canvas",
  extent: "ownership-extent",
  stage: "ownership-stage",
  lines: "ownership-lines",
  sectionLabel: "ownership-section-label",
  card: "ownership-card",
  node: "ownership-node",
  label: "ownership-node-label",
  meta: "ownership-node-meta",
  details: "ownership-inline",
  open: "ownership-open",
  people: "ownership-people",
  peopleHeading: "ownership-subheading",
  relations: "ownership-relations",
  peer: "",
  shared: "ownership-shared",
  sharedCompany: "text-button",
  footer: "network-footer",
  list: "network-list",
  connections: "network-connections",
  roles: "network-role-list",
};

export const colours = {
  link: "#d9e2dc",
  personLink: "#b8b4ad",
  selectedLink: "#528273",
  /** The far-out view's plain cards. */
  root: "#1c6c57",
  company: "#e2ece7",
  person: "#ece9e3",
  outline: "#97a89d",
};

/** What is listed and how many there are. */
export function Counted({ label, count }: { label: string; count: number }) {
  return (
    <>
      {label} <span>{count}</span>
    </>
  );
}

/** Above the graph: the choice to include people. */
export function NetworkHeader({ checkbox }: { checkbox: ReactNode }) {
  return (
    <div className="preview-network-options">
      <label>{checkbox} Personas</label>
    </div>
  );
}

/** How to read the graph, on request. */
export function NetworkNotes({ children }: { children: ReactNode }) {
  return (
    <details className="statement-info network-info">
      <summary>
        <Info size={13} /> Par saistībām
      </summary>
      {children}
    </details>
  );
}
