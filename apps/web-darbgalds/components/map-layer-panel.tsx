"use client";
import type { ReactNode } from "react";
import { entriesOn } from "./map-page/active-layers";
import LayerGroup from "./map-layer-group";
import PaneHeader from "./workbench/pane-header";
import type { Map as MapLibreMap } from "maplibre-gl";
import { MapGeorigaNoiseControl } from "./map-georiga-legend";
import {
  MapInfoFooter,
  MapInfoItem,
  MapInfoProvider,
} from "@shared/components/map-info";
import MapInternetControl from "./map-internet-control";
import MapBaseLayers from "./map-base-layers";
import MapLayerOption from "./map-layer-option";
import MapNoiseControl from "./map-noise-control";
import type { useMapLayerSettings } from "@shared/components/use-map-layer-settings";
import type { Buildings3dStatus } from "@shared/lib/map-georiga-3d";
import type { LayerData } from "@shared/lib/map-layer-data";
import {
  GEORIGA_NOISE_ENTRY,
  INTERNET_ENTRY,
  RIGA_NOISE_ENTRY,
  searchLayers,
} from "@shared/lib/map-layer-search";
import type { RealityStatus } from "@shared/lib/map-reality";

type LayerSettings = ReturnType<typeof useMapLayerSettings>;

type LayerListProps = {
  map: MapLibreMap | null;
  zoom: number;
  data: LayerData;
  settings: LayerSettings;
};

/** The control of one list entry; noise and internet entries switch several layers. */
function LayerEntry({
  kind,
  map,
  zoom,
  data,
  settings,
}: LayerListProps & { kind: string }) {
  const { overlays, changeOverlays } = settings;
  if (kind === INTERNET_ENTRY)
    return (
      <MapInternetControl
        layers={overlays}
        // Internet speed variants are switched without clearing a layer error.
        onChange={(next) => changeOverlays(next, false)}
      />
    );
  if (kind === GEORIGA_NOISE_ENTRY)
    return (
      <MapGeorigaNoiseControl
        layers={overlays}
        metadata={data.vectorMetadata}
        checked={!!data.vectorChecked}
        zoom={zoom}
        map={map}
        onChange={(next) => changeOverlays(next)}
      />
    );
  if (kind === RIGA_NOISE_ENTRY)
    return (
      <MapNoiseControl
        layers={overlays}
        onChange={(next) => changeOverlays(next)}
      />
    );
  return (
    <MapLayerOption
      kind={kind}
      on={!!overlays[kind]}
      map={map}
      zoom={zoom}
      data={data}
      onToggle={(on) => changeOverlays({ ...overlays, [kind]: on })}
    />
  );
}

/** The layer list: map view and cadastre on top, then every overlay by topic. */
export default function MapLayerPanel({
  map,
  zoom,
  data,
  settings,
  realityStatus,
  buildingsStatus,
  priceControl,
  pricesOn,
  canClear,
  onClear,
  onShowSources,
}: LayerListProps & {
  realityStatus: RealityStatus;
  buildingsStatus: Buildings3dStatus;
  priceControl: ReactNode;
  pricesOn: boolean;
  canClear: boolean;
  onClear: () => void;
  onShowSources: () => void;
}) {
  const { query, error } = settings;
  const found = searchLayers(query.trim());
  const searching = !!query.trim();
  const groups = (list: typeof found.national) =>
    list.map(({ group, kinds }) => (
      <LayerGroup
        key={group}
        title={group}
        on={entriesOn(settings.overlays, kinds)}
        forceOpen={searching}
      >
        {kinds.map((kind) => (
          <LayerEntry
            key={kind}
            kind={kind}
            map={map}
            zoom={zoom}
            data={data}
            settings={settings}
          />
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
            disabled={!canClear}
            onClick={onClear}
          >
            Notīrīt
          </button>
        </PaneHeader>
        {error && (
          <p className="map-layer-error" role="alert">
            {error}
          </p>
        )}
        <MapBaseLayers
          settings={settings}
          realityStatus={realityStatus}
          buildingsStatus={buildingsStatus}
        />
        <div className="field map-layer-search">
          <input
            type="search"
            aria-label="Meklēt slāni"
            placeholder="Meklē slāni…"
            value={query}
            onChange={(event) => settings.setQuery(event.target.value)}
          />
        </div>
        {found.prices && (
          <LayerGroup
            title="Darījumu cenas"
            on={Number(pricesOn)}
            forceOpen={searching}
          >
            {priceControl}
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
        <MapInfoItem title="Kartes dati · pārklājums un precizitāte" order={80}>
          <p>
            Slāņa tukša vieta nav apliecinājums, ka nav risku vai ierobežojumu.
            Mērījumi ir aptuveni. Kartes kontūras neaizstāj zemes robežu plānu.
          </p>
          <button
            type="button"
            className="map-source-link"
            onClick={onShowSources}
          >
            Visi kartes datu avoti ↗
          </button>
        </MapInfoItem>
        <MapInfoFooter />
      </div>
    </MapInfoProvider>
  );
}
