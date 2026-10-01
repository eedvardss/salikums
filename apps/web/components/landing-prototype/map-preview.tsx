"use client";

import { useEffect, useRef, useState } from "react";
import "maplibre-gl/dist/maplibre-gl.css";

/** Real cartography, deliberately not an interactive map until the user opens it. */
export default function MapPreview() {
  const container = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let disposed = false;
    let map: import("maplibre-gl").Map | undefined;
    let observer: ResizeObserver | undefined;
    void import("maplibre-gl")
      .then((maplibre) => {
        if (disposed || !container.current) return;
        try {
          maplibre.setWorkerUrl("/map-worker/maplibre-gl-worker.mjs");
          const createdMap = new maplibre.Map({
            container: container.current,
            style: "https://tiles.openfreemap.org/styles/positron",
            center: [24.103, 56.947],
            zoom: 12.4,
            bearing: -20,
            pitch: 0,
            interactive: false,
            attributionControl: false,
            renderWorldCopies: false,
            fadeDuration: 0,
          });
          map = createdMap;
          createdMap.on("error", () => {
            if (!disposed && !createdMap.isStyleLoaded()) setFailed(true);
          });
          createdMap.once("load", () => {
            if (disposed) return;
            setFailed(false);
            for (const layer of createdMap.getStyle().layers) {
              if (
                layer.type === "fill-extrusion" ||
                /poi|housenumber|aeroway|transit/i.test(layer.id)
              )
                createdMap.setLayoutProperty(layer.id, "visibility", "none");
              if (layer.type === "fill" && /water/i.test(layer.id))
                createdMap.setPaintProperty(layer.id, "fill-color", "#b9ceca");
              if (
                layer.type === "fill" &&
                /park|landcover_wood/i.test(layer.id)
              )
                createdMap.setPaintProperty(layer.id, "fill-color", "#d5decf");
            }
          });
          observer = new ResizeObserver(() => map?.resize());
          observer.observe(container.current);
        } catch {
          setFailed(true);
        }
      })
      .catch(() => {
        if (!disposed) setFailed(true);
      });
    return () => {
      disposed = true;
      observer?.disconnect();
      map?.remove();
    };
  }, []);
  return (
    <div className="lp-cartography">
      <div ref={container} className="lp-map-canvas" aria-hidden="true" />
      {failed && <span className="lp-map-fallback">Rīga · Latvija</span>}
      <span className="lp-map-credit">
        <a
          href="https://www.openstreetmap.org/copyright"
          target="_blank"
          rel="noreferrer"
        >
          © OpenStreetMap
        </a>{" "}
        ·{" "}
        <a href="https://openfreemap.org" target="_blank" rel="noreferrer">
          OpenFreeMap
        </a>
        {" · "}
        <a href="https://openmaptiles.org" target="_blank" rel="noreferrer">
          © OpenMapTiles
        </a>
      </span>
    </div>
  );
}
