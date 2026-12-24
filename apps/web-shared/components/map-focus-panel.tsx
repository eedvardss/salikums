"use client";
import type { PropertyFeature } from "@shared/lib/map-property-context";
import type { LayerData } from "@shared/lib/map-layer-data";
import { MapObjectPanel, MapPlacePanel } from "@design/map-object-panel";
import MapSelectionPanel from "@design/map-selection-panel";
import type { useMapInspection } from "./use-map-inspection";
import type { useMapSelection } from "@design/use-map-selection";

/**
 * The sidebar panel for what the user picked: a searched company or address
 * wins over the records at a clicked point, which win over the clicked place.
 */
export default function MapFocusPanel({
  place,
  selection,
  inspection,
  data,
  hidden,
  propertySelected,
  onClosePlace,
  onCloseInspection,
  onOpenHistory,
  onPropertyChange,
}: {
  place: { lng: number; lat: number } | null;
  selection: ReturnType<typeof useMapSelection>;
  inspection: ReturnType<typeof useMapInspection>;
  data: LayerData;
  /** A tool panel covers it. */
  hidden: boolean;
  propertySelected: boolean;
  onClosePlace: () => void;
  onCloseInspection: () => void;
  onOpenHistory: () => void;
  onPropertyChange: (feature: PropertyFeature | null) => void;
}) {
  const chosen = selection.selection;
  return (
    <>
      {place && !chosen && !inspection.shown && (
        <MapPlacePanel
          place={place}
          hidden={hidden}
          onClose={onClosePlace}
          onOpenHistory={onOpenHistory}
          onPropertyChange={onPropertyChange}
        />
      )}
      {inspection.shown && !chosen && (
        <MapObjectPanel
          place={place}
          inspected={inspection.inspected}
          details={inspection.details}
          busy={inspection.inspecting}
          error={inspection.error}
          data={data}
          hidden={hidden}
          onClose={onCloseInspection}
          onOpenHistory={onOpenHistory}
          onPropertyChange={onPropertyChange}
        />
      )}
      {chosen && (
        <MapSelectionPanel
          selection={chosen}
          detail={selection.detail}
          loading={selection.loading}
          error={selection.error}
          hidden={hidden}
          propertySelected={propertySelected}
          onClose={() => selection.select(null)}
          onRetry={selection.retry}
          onLoadMore={selection.loadMore}
          onOpenHistory={onOpenHistory}
          onPropertyChange={onPropertyChange}
        />
      )}
    </>
  );
}
