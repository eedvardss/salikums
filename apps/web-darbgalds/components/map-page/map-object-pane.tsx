import MapMeasurePanel from "../map-measure-panel";
import MapSourcesPanel from "../map-sources-panel";
import { ExplorerFocus } from "@shared/components/map-explorer-parts";
import { MapInfoProvider } from "@shared/components/map-info";
import MapWalkPanel from "@shared/components/map-walk-panel";
import type { MapExplorerState } from "@shared/components/use-map-explorer";

/** The open tool, or else what the user searched or clicked. */
export default function MapObjectPane({
  explorer,
}: {
  explorer: MapExplorerState;
}) {
  const { history, walk, measure, panels } = explorer;
  return (
    <MapInfoProvider>
      <div ref={explorer.setHistorySidebar} hidden={!history.camera} />
      <div hidden={!!history.camera}>
        {walk.open && <MapWalkPanel walk={walk} />}
        {measure.mode && <MapMeasurePanel measure={measure} />}
        <ExplorerFocus explorer={explorer} />
        {panels.sourcesOpen && (
          <MapSourcesPanel
            vectorCadastre={explorer.vectorCadastre}
            onClose={panels.toggleSources}
          />
        )}
      </div>
    </MapInfoProvider>
  );
}
