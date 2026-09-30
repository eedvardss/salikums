import MapView from "@/components/map-view";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Karte",
  description: "Adreses, zemes vienības un uzņēmumi vienā kartē.",
};
export default function MapPage() {
  return <MapView />;
}
