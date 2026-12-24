import MapLoader from "@/components/map-page/map-loader";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Karte",
  description: "Adreses, zemes vienības un uzņēmumi vienā kartē.",
};
export default function MapPage() {
  return <MapLoader />;
}
