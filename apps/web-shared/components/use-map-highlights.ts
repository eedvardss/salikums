"use client";
import { useEffect } from "react";
import * as maplibregl from "maplibre-gl";
import type { GeoJSONSource } from "maplibre-gl";
import { onHoverPoint, onHoverShape } from "../lib/map-hover-point";
import { mapColours } from "@design/map-colours";
import type { PropertyFeature } from "../lib/map-property-context";

/**
 * What the map marks for the sidebar: the clicked place's pin, the place and
 * shape of a hovered sidebar row, and the selected property's outline.
 */
export function useMapHighlights(
  map: maplibregl.Map | null,
  place: { lng: number; lat: number } | null,
  propertyFeature: PropertyFeature | null,
) {
  useEffect(() => {
    if (!map || !place) return;
    const marker = new maplibregl.Marker({ color: mapColours().placePin })
      .setLngLat([place.lng, place.lat])
      .addTo(map);
    return () => {
      marker.remove();
    };
  }, [map, place]);

  // The sidebar marks a hovered row's place (a nearby sale) with a light ring.
  useEffect(() => {
    if (!map) return;
    const element = document.createElement("div");
    element.className = "map-hover-point";
    const marker = new maplibregl.Marker({ element });
    const stop = onHoverPoint((point) => {
      if (!point) return void marker.remove();
      marker.setLngLat([point.lng, point.lat]).addTo(map);
      // Off-screen rows bring the map to them; on-screen ones never move it.
      if (!map.getBounds().contains([point.lng, point.lat]))
        map.easeTo({ center: [point.lng, point.lat], duration: 450 });
    });
    return () => {
      stop();
      marker.remove();
    };
  }, [map]);

  useEffect(() => {
    if (!map) return;
    const clear = () =>
      map
        .getSource<GeoJSONSource>("hover-object")
        ?.setData({ type: "FeatureCollection", features: [] });
    const stop = onHoverShape((shape) =>
      map.getSource<GeoJSONSource>("hover-object")?.setData({
        type: "FeatureCollection",
        features: shape ? [shape] : [],
      }),
    );
    return () => {
      stop();
      clear();
    };
  }, [map]);

  useEffect(() => {
    map?.getSource<GeoJSONSource>("selected-object")?.setData({
      type: "FeatureCollection",
      features: propertyFeature ? [propertyFeature] : [],
    });
  }, [map, propertyFeature]);
}
