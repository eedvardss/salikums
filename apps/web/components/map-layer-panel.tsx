"use client";
import { MapPin } from "lucide-react";
import MapHoverSurface from "./map-hover-surface";
import MapPriceControl from "./map-price-control";
import {
  MapBackgroundLayers,
  MapCadastreLayers,
} from "@shared/components/map-base-layers";
import { MapInfoProvider } from "@shared/components/map-info";
import MapLayerEntry from "@shared/components/map-layer-entry";
import MapLayersInfo from "@shared/components/map-layers-info";
import type { MapExplorerState } from "@shared/components/use-map-explorer";
import { searchLayers } from "@shared/lib/map-layer-search";

/** The sidebar's layer switches: background, 3D, cadastre, prices and overlays. */
export default function MapLayerPanel({
  explorer,
}: {
  explorer: MapExplorerState;
}) {
  const { layers, prices, panels } = explorer;
  const { query, error } = layers;
  const found = searchLayers(query);
  const entry = (kind: string) => (
    <MapLayerEntry key={kind} kind={kind} explorer={explorer} />
  );
  return (
    <MapInfoProvider>
      <div className="map-layer-panel map-layer-frame">
        <MapHoverSurface className="map-layer-scroll">
          <div className="map-layer-heading">
            <h2>Kartes slāņi</h2>
            <button
              type="button"
              className="map-clear-layers"
              disabled={!explorer.canClearLayers}
              onClick={explorer.clearLayers}
            >
              Notīrīt slāņus
            </button>
          </div>
          {error && <p role="alert">{error}</p>}
          <h3>Kartes skats</h3>
          <MapBackgroundLayers explorer={explorer} />
          <h3>Kadastrs</h3>
          <MapCadastreLayers explorer={explorer} />
          <input
            className="map-layer-search"
            type="search"
            aria-label="Meklēt slāni"
            placeholder="Meklē slāni…"
            value={query}
            onChange={(event) => layers.setQuery(event.target.value)}
          />
          {found.prices && <MapPriceControl prices={prices} />}
          {found.national.map(({ group, kinds }) => (
            <section className="map-layer-group" key={group}>
              <h3>{group}</h3>
              {kinds.map(entry)}
            </section>
          ))}
          {found.riga.length > 0 && (
            <section className="map-layer-area" aria-labelledby="map-riga">
              <div className="map-layer-area-head">
                <h3 id="map-riga">
                  <MapPin size={15} aria-hidden="true" />
                  Rīga
                </h3>
                <p className="map-caption">
                  Dati tikai Rīgā un tās tuvākajā apkārtnē
                </p>
              </div>
              {found.riga.map(({ group, kinds }) => (
                <section className="map-layer-group" key={group}>
                  <h4>{group}</h4>
                  {kinds.map(entry)}
                </section>
              ))}
            </section>
          )}
          <MapLayersInfo onShowSources={panels.showSources} />
        </MapHoverSurface>
      </div>
    </MapInfoProvider>
  );
}
