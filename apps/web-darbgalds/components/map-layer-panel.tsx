"use client";
import { entriesOn } from "./map-page/active-layers";
import LayerGroup from "./map-layer-group";
import MapPriceControl from "./map-price-control";
import PaneHeader from "./workbench/pane-header";
import {
  MapBackgroundLayers,
  MapCadastreLayers,
} from "@shared/components/map-base-layers";
import { MapInfoProvider } from "@shared/components/map-info";
import MapLayerEntry from "@shared/components/map-layer-entry";
import MapLayersInfo from "@shared/components/map-layers-info";
import type { MapExplorerState } from "@shared/components/use-map-explorer";
import { searchLayers } from "@shared/lib/map-layer-search";

/** The layer list: map view and cadastre on top, then every overlay by topic. */
export default function MapLayerPanel({
  explorer,
}: {
  explorer: MapExplorerState;
}) {
  const { layers, prices, panels } = explorer;
  const { query, error } = layers;
  const found = searchLayers(query.trim());
  const searching = !!query.trim();
  const groups = (list: typeof found.national) =>
    list.map(({ group, kinds }) => (
      <LayerGroup
        key={group}
        title={group}
        on={entriesOn(layers.overlays, kinds)}
        forceOpen={searching}
      >
        {kinds.map((kind) => (
          <MapLayerEntry key={kind} kind={kind} explorer={explorer} />
        ))}
      </LayerGroup>
    ));
  return (
    <MapInfoProvider>
      <div className="map-layer-panel">
        <PaneHeader level={2} title="Slāņi">
          <button
            type="button"
            className="text-action"
            disabled={!explorer.canClearLayers}
            onClick={explorer.clearLayers}
          >
            Notīrīt
          </button>
        </PaneHeader>
        {error && (
          <p className="map-layer-error" role="alert">
            {error}
          </p>
        )}
        <MapBackgroundLayers explorer={explorer} />
        <MapCadastreLayers explorer={explorer} />
        <div className="field map-layer-search">
          <input
            type="search"
            aria-label="Meklēt slāni"
            placeholder="Meklē slāni…"
            value={query}
            onChange={(event) => layers.setQuery(event.target.value)}
          />
        </div>
        {found.prices && (
          <LayerGroup
            title="Darījumu cenas"
            on={Number(prices.enabled)}
            forceOpen={searching}
          >
            <MapPriceControl prices={prices} />
          </LayerGroup>
        )}
        {groups(found.national)}
        {found.riga.length > 0 && (
          <section aria-labelledby="map-riga">
            <h3 id="map-riga" className="map-layer-area">
              Tikai Rīgā
            </h3>
            {groups(found.riga)}
          </section>
        )}
        {!found.prices && !found.national.length && !found.riga.length && (
          <p className="map-layer-none" role="status">
            Tāda slāņa nav.
          </p>
        )}
        <MapLayersInfo onShowSources={panels.showSources} />
      </div>
    </MapInfoProvider>
  );
}
