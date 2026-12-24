import { useEffect, useState } from "react";
import type { Map as MapLibreMap } from "maplibre-gl";
import { number } from "@shared/lib/format";

/** Ground metres per CSS pixel at the equator at zoom 0, with 512 px tiles. */
const METRES_PER_PIXEL = 78271.517;
const PIXEL_METRES = 0.0254 / 96;

const degrees = (value: number) => value.toFixed(4).replace(".", ",");

/** Where the map stands now, as text; null until it is ready. */
export function useMapView(map: MapLibreMap | null) {
  const [view, setView] = useState<{ centre: string; scale: string } | null>(
    null,
  );
  useEffect(() => {
    if (!map) return;
    const update = () => {
      const { lng, lat } = map.getCenter();
      const ground =
        (METRES_PER_PIXEL * Math.cos((lat * Math.PI) / 180)) /
        2 ** map.getZoom();
      const scale = Number((ground / PIXEL_METRES).toPrecision(2));
      setView({
        centre: `${degrees(lat)}° Z, ${degrees(lng)}° A`,
        scale: `1 : ${number(scale)}`,
      });
    };
    update();
    map.on("moveend", update);
    return () => {
      map.off("moveend", update);
    };
  }, [map]);
  return view;
}
