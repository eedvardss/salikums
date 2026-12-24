/**
 * The graph's link lines. Ownership links end in an arrow; person role links
 * do not. Links of the selected card are highlighted and the rest dimmed.
 */
import type { Network } from "../../lib/types";
import type { OwnershipLayout } from "../../lib/network-layout";
import type { Box } from "../../lib/network-camera";
import { involvesPerson } from "../../lib/network-graph";
import { classes, colours } from "@design/network";
import { roleList } from "../../lib/network-labels";

export default function NetworkEdges({
  layout,
  bounds,
  nodes,
  selected,
  markerId,
  onScreen,
}: {
  layout: OwnershipLayout;
  bounds: Map<string, Box>;
  nodes: Map<string, Network["nodes"][number]>;
  selected: string | null;
  markerId: string;
  onScreen: (box: Box) => boolean;
}) {
  return (
    <svg
      width={layout.width}
      height={layout.height}
      aria-hidden="true"
      className={classes.lines}
    >
      <defs>
        <marker
          id={markerId}
          markerWidth="7"
          markerHeight="7"
          refX="6"
          refY="3.5"
          orient="auto"
        >
          <path
            d="M0 0 L6 3.5 L0 7"
            fill="none"
            stroke="context-stroke"
            strokeWidth="1.1"
          />
        </marker>
      </defs>
      {layout.paths
        .filter((path) => onScreen(bounds.get(path.key)!))
        .map((path) => {
          const highlighted =
            path.source === selected || path.target === selected;
          return (
            <path
              key={path.key}
              d={path.d}
              fill="none"
              stroke={
                highlighted
                  ? colours.selectedLink
                  : nodes.get(path.source)?.type === "person"
                    ? colours.personLink
                    : colours.link
              }
              opacity={selected && !highlighted ? 0.25 : 1}
              strokeWidth={highlighted ? 1.8 : 1.3}
              strokeLinejoin="round"
              markerEnd={
                involvesPerson(path.records, nodes)
                  ? undefined
                  : `url(#${markerId})`
              }
            >
              <title>{roleList(path.records)}</title>
            </path>
          );
        })}
    </svg>
  );
}
