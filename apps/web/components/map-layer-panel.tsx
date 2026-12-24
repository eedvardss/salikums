"use client";
import type { ReactNode } from "react";
import { MapPin } from "lucide-react";
import type { Map as MapLibreMap } from "maplibre-gl";
import { MapGeorigaNoiseControl } from "./map-georiga-legend";
import MapHoverSurface from "./map-hover-surface";
import {
  MapInfoFooter,
  MapInfoItem,
  MapInfoProvider,
} from "@shared/components/map-info";
import MapInternetControl from "./map-internet-control";
import {
  BaseMapSource,
  BaseMapSwitch,
  Buildings3dControl,
  PhotoModelNote,
} from "./map-layer-base-controls";
import MapLayerIcon from "./map-layer-icon";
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

function CadastreCheckbox({
  kind,
  label,
  checked,
  onChange,
}: {
  kind: "parcels" | "buildings";
  label: string;
  checked: boolean;
  onChange: (on: boolean) => void;
}) {
  return (
    <label>
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
      />{" "}
      <MapLayerIcon kind={kind} />
      <span>{label}</span>
    </label>
  );
}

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

/** The sidebar's layer switches: background, 3D, cadastre, prices and overlays. */
export default function MapLayerPanel({
  map,
  zoom,
  data,
  settings,
  realityStatus,
  buildingsStatus,
  priceControl,
  canClear,
  onClear,
  onShowSources,
}: LayerListProps & {
  realityStatus: RealityStatus;
  buildingsStatus: Buildings3dStatus;
  priceControl: ReactNode;
  canClear: boolean;
  onClear: () => void;
  onShowSources: () => void;
}) {
  const { photo, buildings3d, buildingModel, query, error } = settings;
  const found = searchLayers(query);
  const entry = (kind: string) => (
    <LayerEntry
      key={kind}
      kind={kind}
      map={map}
      zoom={zoom}
      data={data}
      settings={settings}
    />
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
              disabled={!canClear}
              onClick={onClear}
            >
              Notīrīt slāņus
            </button>
          </div>
          {error && <p role="alert">{error}</p>}
          <h3>Kartes skats</h3>
          <BaseMapSwitch photo={photo} onChange={settings.changePhoto} />
          {photo && buildings3d && buildingModel === "auto" && (
            <PhotoModelNote status={realityStatus} />
          )}
          <BaseMapSource photo={photo} />
          <Buildings3dControl
            on={buildings3d}
            photo={photo}
            model={buildingModel}
            status={buildingsStatus}
            onChange={settings.setBuildings3d}
            onModelChange={settings.setBuildingModel}
          />
          <h3>Kadastrs</h3>
          <CadastreCheckbox
            kind="parcels"
            label="Zemes vienības"
            checked={settings.parcels}
            onChange={settings.changeParcels}
          />
          <CadastreCheckbox
            kind="buildings"
            label="Ēkas"
            checked={settings.buildings}
            onChange={settings.changeBuildings}
          />
          <input
            className="map-layer-search"
            type="search"
            aria-label="Meklēt slāni"
            placeholder="Meklē slāni…"
            value={query}
            onChange={(event) => settings.setQuery(event.target.value)}
          />
          {found.prices && priceControl}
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
          <MapInfoItem
            title="Kartes dati · pārklājums un precizitāte"
            order={80}
          >
            <p>
              Slāņa tukša vieta nav apliecinājums, ka nav risku vai
              ierobežojumu. Mērījumi ir aptuveni. Kartes kontūras neaizstāj
              zemes robežu plānu.
            </p>
            <button className="map-source-link" onClick={onShowSources}>
              Visi kartes datu avoti ↗
            </button>
          </MapInfoItem>
          <MapInfoFooter />
        </MapHoverSurface>
      </div>
    </MapInfoProvider>
  );
}
