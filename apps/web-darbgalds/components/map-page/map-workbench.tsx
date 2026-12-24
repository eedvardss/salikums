"use client";
import { useEffect, useState } from "react";
import SiteLinks from "../site/site-links";
import MapLayerPanel from "../map-layer-panel";
import MapSearch from "../map-search";
import {
  useMapExplorer,
  type MapExplorerState,
} from "@shared/components/use-map-explorer";
import { activeCount } from "./active-layers";
import MapStage from "./map-stage";
import MapObjectPane from "./map-object-pane";
import MapStart from "./map-start";
import MapTools, { useMapTools } from "./map-tools";
import { useKeepPlaceInView } from "./use-keep-place-in-view";
import { useMapView } from "./use-map-view";
import styles from "./map-workbench.module.css";

type Pane = "map" | "layers" | "object";

/** Layers on the left, the map, and on the right the open tool or what was picked. */
export default function MapWorkbench() {
  const explorer = useMapExplorer();
  const { history, panels, focused } = explorer;
  const shown = !!history.camera || panels.anyOpen || focused;
  // Narrow screens show one pane at a time; a new pick or tool brings its own.
  const [pane, setPane] = useState<Pane>("map");
  useEffect(() => setPane(shown ? "object" : "map"), [shown]);
  useKeepPlaceInView(explorer.map, explorer.place);
  const tools = useMapTools(explorer);
  return (
    <main
      id="main"
      ref={explorer.root}
      className={`map-page ${styles.page}`}
      data-pane={pane}
      aria-label="Latvijas adreses un uzņēmumi kartē"
    >
      <h1 className="sr-only">Karte</h1>
      <PaneTabs
        pane={pane}
        layers={activeCount(explorer)}
        picked={shown}
        onChoose={setPane}
      />
      <div className={styles.toolbar}>
        <MapSearch
          search={explorer.search}
          onChoose={explorer.choose}
          onSubmit={explorer.submitSearch}
        />
        <MapTools tools={tools} />
      </div>
      <aside className={styles.layers} aria-label="Slāņi">
        <MapLayerPanel explorer={explorer} />
        <SiteLinks className={styles.siteLinks} />
      </aside>
      <MapStage explorer={explorer} className={styles.stage} />
      <aside className={styles.object} aria-label="Objekts">
        <MapObjectPane explorer={explorer} />
        {!shown && <MapStart tools={tools} />}
      </aside>
      <Status explorer={explorer} />
    </main>
  );
}

function Status({ explorer }: { explorer: MapExplorerState }) {
  const view = useMapView(explorer.map);
  return (
    <footer className={styles.status}>
      <span>{view?.centre}</span>
      <span>{view && `≈ ${view.scale}`}</span>
      <span>Ieslēgti slāņi: {activeCount(explorer)}</span>
    </footer>
  );
}

function PaneTabs({
  pane,
  layers,
  picked,
  onChoose,
}: {
  pane: Pane;
  layers: number;
  /** Something waits in the object pane. */
  picked: boolean;
  onChoose: (pane: Pane) => void;
}) {
  const tabs: [Pane, string][] = [
    ["map", "Karte"],
    ["layers", layers ? `Slāņi (${layers})` : "Slāņi"],
    ["object", picked ? "Objekts •" : "Objekts"],
  ];
  return (
    <div className={styles.tabs} role="group" aria-label="Kartes rūtis">
      {tabs.map(([key, label]) => (
        <button
          key={key}
          type="button"
          data-tab={key}
          aria-pressed={pane === key}
          onClick={() => onChoose(key)}
        >
          {label}
        </button>
      ))}
    </div>
  );
}
