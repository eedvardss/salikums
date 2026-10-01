"use client";

import dynamic from "next/dynamic";
import "./map-explorer.css";
import "./map-framed.css";
import "./map-balts.css";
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
