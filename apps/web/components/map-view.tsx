"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import "maplibre-gl/dist/maplibre-gl.css";
import "./map-explorer.css";
import "./map-framed.css";
import "./map-styles/rail-and-canvas.css";
import "./map-styles/place-analysis.css";
import "./map-styles/selection-and-search.css";
import "./map-styles/place-detail.css";
import "./map-styles/selection-context-and-cadastre.css";
import "./map-styles/legends-and-lockers.css";
// Keep detail styles in the route bundle during dynamic map refreshes.
import "@design/map-property-values.module.css";
import "@design/map-property-deals.module.css";
import "@design/map-property-construction.module.css";
import "./place-utilities.module.css";
import "@design/map-info.module.css";
// Load travel controls with the route, before the dynamically imported map.
import "./map-walk.module.css";
import "./map-travel-controls.module.css";
import "./map-internet-control.module.css";
import "./map-styles/time-machine-viewer.css";
import "./map-styles/time-machine-catalog.css";
import "./map-styles/time-machine-map-mode.css";
import "./map-styles/time-machine-comparison.css";
import "./map-styles/time-machine-timeline.css";
const loading = (
  <main id="main" className="map-page">
    <div className="map-loading" role="status">
      Ielādē karti…
    </div>
  </main>
);
const MapExplorer = dynamic(() => import("./map-explorer"), {
  ssr: false,
  loading: () => loading,
});
export default function MapView() {
  // The explorer restores its camera, selection and layers from
  // window.location. On an in-site link the router commits the new URL only
  // after the first render, so wait one commit or ?company= reads as empty.
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  return mounted ? <MapExplorer /> : loading;
}
