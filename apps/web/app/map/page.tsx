import MapView from "@/components/map-view";
import { mapPageMetadata } from "@shared/lib/map-page";

export const metadata = mapPageMetadata;

export default function MapPage() {
  return <MapView />;
}
