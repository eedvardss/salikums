"use client";
import { useState } from "react";
import type { Overlays } from "@shared/lib/map-layer-data";
import type { MapUrlState } from "@shared/lib/map-url-state";

/**
 * The layer switches the layer panel edits (base map, cadastre, 3D buildings
 * and overlays), restored from the URL, with the last layer loading error.
 * Switching a layer clears that error.
 */
export function useMapLayerSettings(restored: MapUrlState) {
  const [photo, setPhoto] = useState(restored.photo);
  const [parcels, setParcels] = useState(restored.parcels);
  const [buildings, setBuildings] = useState(restored.buildings);
  const [buildings3d, setBuildings3d] = useState(restored.buildings3d);
  const [buildingModel, setBuildingModel] = useState(restored.buildingModel);
  const [overlays, setOverlays] = useState<Overlays>(restored.overlays);
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");

  return {
    photo,
    parcels,
    buildings,
    buildings3d,
    buildingModel,
    overlays,
    /** The layer panel's search text. */
    query,
    error,
    setBuildings3d,
    setBuildingModel,
    setQuery,
    setError,
    /** Any of these layers is switched on. */
    anyOn:
      parcels ||
      buildings ||
      buildings3d ||
      Object.values(overlays).some(Boolean),
    changePhoto(value: boolean) {
      setPhoto(value);
      setError("");
    },
    changeParcels(value: boolean) {
      setError("");
      setParcels(value);
    },
    changeBuildings(value: boolean) {
      setError("");
      setBuildings(value);
    },
    changeOverlays(next: Overlays, clearError = true) {
      if (clearError) setError("");
      setOverlays(next);
    },
    clear() {
      setParcels(false);
      setBuildings(false);
      setBuildings3d(false);
      setOverlays({});
      setError("");
    },
  };
}
