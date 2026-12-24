"use client";
import {
  BaseMapSource,
  BaseMapSwitch,
  Buildings3dControl,
  PhotoModelNote,
} from "./map-layer-base-controls";
import type { useMapLayerSettings } from "@shared/components/use-map-layer-settings";
import type { Buildings3dStatus } from "@shared/lib/map-georiga-3d";
import type { RealityStatus } from "@shared/lib/map-reality";

function CadastreCheckbox({
  label,
  checked,
  onChange,
}: {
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
      <span>{label}</span>
    </label>
  );
}

/** The map's background, 3D buildings and cadastre. */
export default function MapBaseLayers({
  settings,
  realityStatus,
  buildingsStatus,
}: {
  settings: ReturnType<typeof useMapLayerSettings>;
  realityStatus: RealityStatus;
  buildingsStatus: Buildings3dStatus;
}) {
  const { photo, buildings3d, buildingModel } = settings;
  return (
    <>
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
      <CadastreCheckbox
        label="Zemes vienības"
        checked={settings.parcels}
        onChange={settings.changeParcels}
      />
      <CadastreCheckbox
        label="Ēkas"
        checked={settings.buildings}
        onChange={settings.changeBuildings}
      />
    </>
  );
}
