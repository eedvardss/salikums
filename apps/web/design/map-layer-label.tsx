import type { ReactNode } from "react";
import MapLayerIcon from "@/components/map-layer-icon";

/** A layer's name in the layer list, with its icon in front. */
export default function MapLayerLabel({
  kind,
  children,
}: {
  kind: string;
  children: ReactNode;
}) {
  return (
    <>
      <MapLayerIcon kind={kind} />
      <span className="map-layer-name">{children}</span>
    </>
  );
}
