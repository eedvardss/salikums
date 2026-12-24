"use client";
import MapLayerLabel from "@design/map-layer-label";
import {
  BaseMapSource,
  BaseMapSwitch,
  Buildings3dControl,
  PhotoModelNote,
} from "./map-layer-base-controls";
import type { MapExplorerState } from "./use-map-explorer";

type Props = { explorer: MapExplorerState };

/** The map's background and its 3D buildings. */
export function MapBackgroundLayers({ explorer }: Props) {
  const { layers, realityStatus, buildingsStatus } = explorer;
  const { photo, buildings3d, buildingModel } = layers;
  return (
    <>
      <BaseMapSwitch photo={photo} onChange={layers.changePhoto} />
      {photo && buildings3d && buildingModel === "auto" && (
        <PhotoModelNote status={realityStatus} />
      )}
      <BaseMapSource photo={photo} />
      <Buildings3dControl
        on={buildings3d}
        photo={photo}
        model={buildingModel}
        status={buildingsStatus}
        onChange={layers.setBuildings3d}
        onModelChange={layers.setBuildingModel}
      />
    </>
  );
}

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
      />
      <MapLayerLabel kind={kind}>{label}</MapLayerLabel>
    </label>
  );
}

/** Outlines of the land units and buildings. */
export function MapCadastreLayers({ explorer: { layers } }: Props) {
  return (
    <>
      <CadastreCheckbox
        kind="parcels"
        label="Zemes vienības"
        checked={layers.parcels}
        onChange={layers.changeParcels}
      />
      <CadastreCheckbox
        kind="buildings"
        label="Ēkas"
        checked={layers.buildings}
        onChange={layers.changeBuildings}
      />
    </>
  );
}
