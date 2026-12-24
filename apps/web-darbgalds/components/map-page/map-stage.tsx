import {
  ExplorerCanvas,
  ExplorerNotices,
} from "@shared/components/map-explorer-parts";
import type { MapExplorerState } from "@shared/components/use-map-explorer";

/** The map itself; fills the box `className` gives it. */
export default function MapStage({
  explorer,
  className,
}: {
  explorer: MapExplorerState;
  className: string;
}) {
  return (
    <div className={className}>
      <ExplorerCanvas explorer={explorer} />
      <ExplorerNotices explorer={explorer} layerError={explorer.layers.error} />
    </div>
  );
}
