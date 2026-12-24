import MapLoader from "@/components/map-page/map-loader";
import { mapPageMetadata } from "@shared/lib/map-page";

export const metadata = mapPageMetadata;

export default function MapPage() {
  return <MapLoader />;
}
