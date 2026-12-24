"use client";
import MapHoverSurface from "@/components/map-hover-surface";
import {
  PlaceFacts,
  PlaceFindings,
  PlaceSources,
  usePlaceReport,
} from "@shared/components/place-report";
import type { PlacePoint } from "@shared/lib/place-analysis";

/**
 * Everything the public registers say about one point, in the order a person
 * needs it: what stands out, then what was checked and what could not be.
 */
export default function PlaceAnalysisPanel({ point }: { point: PlacePoint }) {
  const report = usePlaceReport(point);
  return (
    <section
      className="place"
      aria-label="Vietas analīze"
      aria-busy={report.busy}
    >
      <header className="place-head">
        <span className="map-eyebrow">Vietas analīze</span>
      </header>
      <PlaceFacts report={report} />
      <MapHoverSurface
        className="place-findings"
        itemSelector=".place-check > summary"
      >
        <PlaceFindings report={report} />
      </MapHoverSurface>
      <PlaceSources report={report} />
    </section>
  );
}
