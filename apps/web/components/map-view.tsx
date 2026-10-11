"use client";

import dynamic from "next/dynamic";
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
import "./map-property-values.module.css";
import "./map-property-deals.module.css";
import "./map-property-construction.module.css";
import "./place-utilities.module.css";
import "./map-info.module.css";
// Load travel controls with the route, before the dynamically imported map.
import "./map-walk.module.css";
import "./map-travel-controls.module.css";
import "./map-internet-control.module.css";
import "./map-time-machine.css";
const MapExplorer = dynamic(() => import("./map-explorer"), {
  ssr: false,
  loading: () => (
    <main id="main" className="map-page">
      <div className="map-loading" role="status">
        Ielādē karti…
      </div>
    </main>
  ),
});
export default function MapView() {
  return <MapExplorer />;
}
