/** Far-zoomed-out cards: plain rectangles, coloured by kind, without text. */
import type { OwnershipLayout } from "../../lib/network-layout";
import { CARD_HEIGHT, CARD_WIDTH } from "../../lib/network-layout";
import { classes, colours } from "@design/network";
import type { Box } from "../../lib/network-camera";

export default function NetworkOverview({
  layout,
  root,
  onScreen,
}: {
  layout: OwnershipLayout;
  root: string;
  onScreen: (box: Box) => boolean;
}) {
  return (
    <svg
      className={classes.lines}
      width={layout.width}
      height={layout.height}
      aria-hidden="true"
    >
      {layout.companies
        .filter((node) => {
          const p = layout.coords.get(node.id)!;
          return onScreen({
            x: p.x,
            y: p.y,
            width: CARD_WIDTH,
            height: CARD_HEIGHT,
          });
        })
        .map((node) => {
          const p = layout.coords.get(node.id)!;
          return (
            <rect
              key={node.id}
              x={p.x}
              y={p.y}
              width={CARD_WIDTH}
              height={CARD_HEIGHT}
              fill={
                node.id === root
                  ? colours.root
                  : node.type === "person"
                    ? colours.person
                    : colours.company
              }
              stroke={colours.outline}
            />
          );
        })}
    </svg>
  );
}
