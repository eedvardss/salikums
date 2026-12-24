"use client";
import dynamic from "next/dynamic";
import MapLoader from "@shared/components/map-loader";
import "../map-page-styles";
import styles from "./map-workbench.module.css";

const loading = (
  <main id="main" className={`map-page ${styles.page}`}>
    <p className="map-loading" role="status">
      Ielādē karti…
    </p>
  </main>
);
const MapWorkbench = dynamic(() => import("./map-workbench"), {
  ssr: false,
  loading: () => loading,
});

export default function MapPage() {
  return <MapLoader page={MapWorkbench} loading={loading} />;
}
