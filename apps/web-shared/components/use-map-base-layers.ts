"use client";
import { useEffect, useState } from "react";
import type { Map as MapLibreMap } from "maplibre-gl";
import type { BuildingModel } from "@shared/lib/map-georiga-3d";
import {
  loadGeoriga3d,
  RELIEF_CONTOUR_LAYERS,
} from "@shared/lib/map-georiga-3d";
import { coverageFilter } from "@shared/lib/map-reality";

type Bounds = [number, number, number, number];

/**
 * Keeps the base layers installed with the map in step with the layer
 * switches: photo base map, cadastre contrast, 3D buildings and relief
 * contours. Reports when this server has no relief model.
 */
export function useMapBaseLayers(
  map: MapLibreMap | null,
  settings: {
    photo: boolean;
    buildings3d: boolean;
    buildingModel: BuildingModel;
    /** The relief overlay is on. */
    relief: boolean;
    /** Where a GEO RĪGA building model is drawn. */
    georigaCoverage: Bounds[];
    /** Where the textured photo model is drawn. */
    realityCoverage: Bounds[];
  },
) {
  const {
    photo,
    buildings3d,
    buildingModel,
    relief,
    georigaCoverage,
    realityCoverage,
  } = settings;
  const [reliefMissing, setReliefMissing] = useState(false);

  useEffect(() => {
    if (!map) return;
    map.setLayoutProperty(
      "photo-map",
      "visibility",
      photo ? "visible" : "none",
    );
    map.setPaintProperty("parcels", "raster-brightness-min", photo ? 0.8 : 0);
    map.setPaintProperty("parcels", "raster-brightness-max", photo ? 1 : 0.3);
    map.setPaintProperty("buildings", "raster-opacity", photo ? 0.15 : 0.38);
  }, [map, photo]);

  useEffect(() => {
    if (!map) return;
    // Keep the flat footprints at all detailed zooms when 3D is off.
    if (map.getLayer("building"))
      map.setLayerZoomRange("building", 12, buildings3d ? 14 : 24);
    map.setLayoutProperty(
      "building-3d",
      "visibility",
      buildings3d ? "visible" : "none",
    );
  }, [map, buildings3d]);

  // The plain extruded buildings stay everywhere the textured photo model or a
  // GEO RĪGA building model is absent (outside its coverage, still loading,
  // or not prepared on this server).
  useEffect(() => {
    if (!map) return;
    const covered = !buildings3d
      ? null
      : buildingModel !== "auto"
        ? georigaCoverage
        : photo
          ? realityCoverage
          : null;
    const timer = setTimeout(() => {
      map.setFilter(
        "building-3d",
        (covered ? coverageFilter(covered) : null) as never,
      );
    }, 120);
    return () => clearTimeout(timer);
  }, [
    map,
    realityCoverage,
    georigaCoverage,
    photo,
    buildings3d,
    buildingModel,
  ]);

  // DTM contours follow the relief overlay (its hillshade is a catalogue raster).
  useEffect(() => {
    if (!map) return;
    for (const id of RELIEF_CONTOUR_LAYERS)
      if (map.getLayer(id))
        map.setLayoutProperty(id, "visibility", relief ? "visible" : "none");
  }, [map, relief]);
  useEffect(() => {
    if (!relief) return;
    let current = true;
    loadGeoriga3d()
      .then((manifest) => {
        if (current) setReliefMissing(!manifest.dtm.available);
      })
      .catch(() => {});
    return () => {
      current = false;
    };
  }, [relief]);

  return { reliefMissing };
}
