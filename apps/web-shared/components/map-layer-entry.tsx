"use client";
import { MapGeorigaNoiseControl } from "./map-georiga-legend";
import MapInternetControl from "./map-internet-control";
import MapLayerOption from "./map-layer-option";
import MapNoiseControl from "./map-noise-control";
import type { MapExplorerState } from "./use-map-explorer";
import {
  GEORIGA_NOISE_ENTRY,
  INTERNET_ENTRY,
  RIGA_NOISE_ENTRY,
} from "../lib/map-layer-search";

/** The control of one entry of the layer list; noise and internet entries switch several layers. */
export default function MapLayerEntry({
  kind,
  explorer,
}: {
  kind: string;
  explorer: MapExplorerState;
}) {
  const { map, zoom, layerData: data } = explorer;
  const { overlays, changeOverlays } = explorer.layers;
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
