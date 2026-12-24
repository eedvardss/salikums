"use client";
import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import "../map-page-styles";
import styles from "./map-workbench.module.css";

const loading = () => (
  <main id="main" className={`map-page ${styles.page}`}>
    <p className="map-loading" role="status">
      Ielādē karti…
    </p>
  </main>
);
const MapWorkbench = dynamic(() => import("./map-workbench"), {
  ssr: false,
  loading,
});

/** Loads the map in the browser, once the router has set the URL. */
export default function MapLoader() {
  // The explorer restores its camera, selection and layers from
  // window.location. On an in-site link the router commits the new URL only
  // after the first render, so wait one commit or ?company= reads as empty.
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  return mounted ? <MapWorkbench /> : loading();
}
