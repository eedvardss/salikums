"use client";

import dynamic from "next/dynamic";
import "maplibre-gl/dist/maplibre-gl.css";
import "./map-explorer.css";
import "./map-framed.css";
import "./map-balts.css";
// Keep detail styles in the route bundle during dynamic map refreshes.
import "./map-property-values.module.css";
import "./place-utilities.module.css";
import "./map-info.module.css";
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
export default function MapView({
  previewVariant,
}: { previewVariant?: string } = {}) {
  return <MapExplorer previewVariant={previewVariant} />;
}
