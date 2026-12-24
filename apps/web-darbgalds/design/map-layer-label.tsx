import type { ReactNode } from "react";
import MapMarkerIcon from "@shared/components/map-marker-icon";

/** A layer's name in the layer list, followed by the marker it draws on the map, if any. */
export default function MapLayerLabel({
  kind,
  children,
}: {
  kind: string;
  children: ReactNode;
}) {
  return (
    <>
      <span className="map-layer-name">{children}</span>
      <MapMarkerIcon kind={kind} />
    </>
  );
}
