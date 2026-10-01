"use client";

import { useEffect, useRef, useState } from "react";
import type { StyleSpecification } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";

type Tone = "default" | "ember" | "paper" | "maps";
type Palette = Record<
  | "background"
  | "water"
  | "park"
  | "wood"
  | "residential"
  | "building"
  | "minor"
  | "major"
  | "motorway"
  | "casing"
  | "rail"
  | "waterway"
  | "boundary"
  | "label"
  | "halo",
  string
>;

// Re-toned versions of the same OpenFreeMap cartography for the new designs.
const palettes: Record<Exclude<Tone, "default">, Palette> = {
  ember: {
    background: "#0f0c09",
    water: "#080605",
    park: "#130f0a",
    wood: "#140f0a",
    residential: "#110d09",
    building: "#1b150e",
    minor: "#33291c",
    major: "#66502d",
    motorway: "#876534",
    casing: "#0f0c09",
    rail: "#2c2318",
    waterway: "#2a2016",
    boundary: "#5a4528",
    label: "#a8987c",
    halo: "#0f0c09",
  },
  maps: {
    background: "#f1efe9",
    water: "#b4d8e6",
    park: "#d4e7c5",
    wood: "#cfe2c0",
    residential: "#ece9e2",
    building: "#e5e1d8",
    minor: "#ffffff",
    major: "#fffdf8",
    motorway: "#f8d98f",
    casing: "#dcd8cd",
    rail: "#d6d2c8",
    waterway: "#a9d0df",
    boundary: "#c7c1b3",
    label: "#3c3c43",
    halo: "#f1efe9",
  },
  paper: {
    background: "#ece5d5",
    water: "#c6d1d3",
    park: "#dfe0c6",
    wood: "#d6dabb",
    residential: "#e8dfce",
    building: "#e0d6c2",
    minor: "#fbf8f0",
    major: "#fffdf8",
    motorway: "#fffdf8",
    casing: "#d8ceba",
    rail: "#cfc4ae",
    waterway: "#b7c6ca",
    boundary: "#b5a688",
    label: "#4b4536",
    halo: "#ece5d5",
  },
};

const styleUrl = "https://tiles.openfreemap.org/styles/positron";

/** Recolours the style document itself, so the default palette never renders. */
function toneStyle(style: StyleSpecification, palette: Palette) {
  for (const layer of style.layers) {
    const id = layer.id;
    const paint: Record<string, unknown> = { ...(layer.paint ?? {}) };
    if (layer.type === "background") {
      paint["background-color"] = palette.background;
    } else if (layer.type === "fill") {
      paint["fill-color"] = /water/.test(id)
        ? palette.water
        : /landcover_wood/.test(id)
          ? palette.wood
          : /park/.test(id)
            ? palette.park
            : /residential/.test(id)
              ? palette.residential
              : /building/.test(id)
                ? palette.building
                : palette.background;
      paint["fill-opacity"] = 1;
    } else if (layer.type === "line") {
      const color = /dashline|aeroway/.test(id)
        ? null
        : /casing/.test(id)
          ? palette.casing
          : /waterway/.test(id)
            ? palette.waterway
            : /boundary/.test(id)
              ? palette.boundary
              : /railway/.test(id)
                ? palette.rail
                : /motorway/.test(id)
                  ? palette.motorway
                  : /major/.test(id)
                    ? palette.major
                    : palette.minor;
      if (color) paint["line-color"] = color;
      else paint["line-opacity"] = 0;
    } else if (layer.type === "symbol") {
      paint["text-color"] = palette.label;
      paint["text-halo-color"] = palette.halo;
      if (/shield/.test(id))
        layer.layout = { ...(layer.layout ?? {}), visibility: "none" };
    }
    layer.paint = paint as typeof layer.paint;
  }
  return style;
}

type PreviewProps = {
  tone?: Tone;
  center?: [number, number];
  zoom?: number;
  bearing?: number;
};

/** Real cartography, deliberately not an interactive map until the user opens it. */
export default function MapPreview({
  tone = "default",
  center = [24.103, 56.947],
  zoom = 12.4,
  bearing = -20,
}: PreviewProps = {}) {
  const container = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let disposed = false;
    let map: import("maplibre-gl").Map | undefined;
    let observer: ResizeObserver | undefined;
    const styled: Promise<string | StyleSpecification> =
      tone === "default"
        ? Promise.resolve(styleUrl)
        : fetch(styleUrl)
            .then((response) => response.json() as Promise<StyleSpecification>)
            .then((style) => toneStyle(style, palettes[tone]));
    void Promise.all([import("maplibre-gl"), styled])
      .then(([maplibre, style]) => {
        if (disposed || !container.current) return;
        try {
          maplibre.setWorkerUrl("/map-worker/maplibre-gl-worker.mjs");
          const createdMap = new maplibre.Map({
            container: container.current,
            style,
            center,
            zoom,
            bearing,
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
              if (tone !== "default") continue;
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
    // The map is created once; its tone and camera are fixed per design.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return (
    <div className="lp-cartography" data-tone={tone}>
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
