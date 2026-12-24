import { ExplorerCanvas, ExplorerNotices } from "../map-explorer-panels";
import type { MapExplorerState } from "../use-map-explorer";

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
