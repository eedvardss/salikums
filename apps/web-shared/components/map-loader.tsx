"use client";
import { useEffect, useState, type ComponentType, type ReactNode } from "react";

/** Shows the map page in the browser, once the router has set the URL. */
export default function MapLoader({
  page: Page,
  loading,
}: {
  /** The page, imported in the browser only: the map cannot be drawn on the server. */
  page: ComponentType;
  loading: ReactNode;
}) {
  // The explorer restores its camera, selection and layers from
  // window.location. On an in-site link the router commits the new URL only
  // after the first render, so wait one commit or ?company= reads as empty.
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  return mounted ? <Page /> : loading;
}
