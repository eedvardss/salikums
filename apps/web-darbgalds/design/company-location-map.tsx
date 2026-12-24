"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowUpRight, MapPin } from "lucide-react";
import "maplibre-gl/dist/maplibre-gl.css";
import { absolutizeStyle, BASE_STYLE_URL } from "@shared/lib/map-basemap";
import styles from "@/components/company-location-map.module.css";

export type MapPoint = {
  latitude: number;
  longitude: number;
  precision: string;
};

/** A small still map of a registered address point from the local VZD snapshot. */
export default function CompanyLocationMap({
  company,
  point,
  label,
  children,
}: {
  company: string;
  point: MapPoint;
  label: string;
  /** Shown on a card over the map's lower-left corner (the address). */
  children?: ReactNode;
}) {
  const [ready, setReady] = useState(false);
  const overlay = !!children;
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!container.current) return;
    let map: import("maplibre-gl").Map | null = null;
    let cancelled = false;
    setReady(false);
    import("maplibre-gl").then((maplibregl) => {
      if (cancelled || !container.current) return;
      // The same first-party worker build the full map uses.
      maplibregl.setWorkerUrl("/map-worker/maplibre-gl-worker.mjs");
      const center: [number, number] = [point.longitude, point.latitude];
      try {
        map = new maplibregl.Map({
          container: container.current,
          center,
          zoom: 14.6,
          interactive: false,
          // Credited in the caption: a control inside the link would nest links.
          attributionControl: false,
          fadeDuration: 0,
        });
      } catch {
        // No WebGL in this browser: the address and the link still work.
        return;
      }
      // With the address card over the left part, centre the pin in the uncovered part.
      if (overlay && window.matchMedia("(min-width: 641px)").matches)
        map.setPadding({
          left: Math.min(container.current.clientWidth * 0.45, 460),
          top: 0,
          right: 0,
          bottom: 0,
        });
      map.setStyle(BASE_STYLE_URL, {
        transformStyle: (_previous, next) =>
          absolutizeStyle(next, window.location.origin),
      });
      const pin = document.createElement("span");
      pin.className = styles.pin;
      new maplibregl.Marker({ element: pin }).setLngLat(center).addTo(map);
      map.once("idle", () => !cancelled && setReady(true));
    });
    return () => {
      cancelled = true;
      map?.remove();
    };
  }, [point.latitude, point.longitude, overlay]);

  return (
    <figure className={styles.card}>
      <Link
        href={`/map?company=${company}`}
        className={styles.map}
        data-ready={ready || undefined}
        aria-label={`Vietas analīze kartē: ${label}`}
      >
        <div ref={container} className={styles.canvas} aria-hidden="true" />
        <span className={styles.open} aria-hidden="true">
          <MapPin size={14} /> Vietas analīze kartē <ArrowUpRight size={13} />
        </span>
      </Link>
      {children && <div className={styles.overlay}>{children}</div>}
      <figcaption>
        <span>
          {point.precision === "parent_building_address"
            ? "Juridiskās adreses ēka"
            : "Juridiskā adrese"}
        </span>
        <small>
          <a href="https://openfreemap.org" target="_blank" rel="noreferrer">
            OpenFreeMap
          </a>{" "}
          <a
            href="https://www.openstreetmap.org/copyright"
            target="_blank"
            rel="noreferrer"
          >
            © OpenStreetMap
          </a>
        </small>
      </figcaption>
    </figure>
  );
}
