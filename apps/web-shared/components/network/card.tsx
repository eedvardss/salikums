/**
 * One company or person card on the graph. The card button selects it; its
 * details (passed as children) show while it is expanded.
 */
import type { ReactNode } from "react";
import { Building2, ChevronDown, UserRound } from "lucide-react";
import type { Network } from "../../lib/types";
import { CARD_WIDTH } from "../../lib/network-layout";
import { classes } from "@design/network";
import { nodeTitle, personCount } from "../../lib/network-labels";

export default function NetworkCard({
  node,
  position,
  height,
  isRoot,
  expanded,
  people,
  onSelect,
  children,
}: {
  node: Network["nodes"][number];
  position: { x: number; y: number };
  height: number;
  isRoot: boolean;
  expanded: boolean;
  /** Distinct people linked to this node. */
  people: number;
  onSelect: (id: string) => void;
  children?: ReactNode;
}) {
  return (
    <div
      className={classes.card}
      data-person={node.type === "person" || undefined}
      data-root={isRoot || undefined}
      data-expanded={expanded || undefined}
      style={{ left: position.x, top: position.y, width: CARD_WIDTH, height }}
    >
      <button
        type="button"
        className={classes.node}
        aria-label={`${node.label}: parādīt saistības`}
        aria-expanded={expanded}
        onClick={() => onSelect(node.id)}
        title={node.label}
      >
        {node.type === "person" ? (
          <UserRound size={17} strokeWidth={1.6} />
        ) : (
          <Building2 size={17} strokeWidth={1.6} />
        )}
        <span className={classes.label}>{nodeTitle(node)}</span>
        <span className={classes.meta}>
          {people > 0 ? (
            <>
              <UserRound size={12} />
              {personCount(people)}
            </>
          ) : node.type === "person" ? (
            "Persona"
          ) : (
            node.registration_number || ""
          )}
          <ChevronDown size={12} />
        </span>
      </button>
      {children}
    </div>
  );
}
