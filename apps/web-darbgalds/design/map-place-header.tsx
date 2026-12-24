import MapHistoryShortcut from "@/components/map-history-shortcut";
import MapPanelHeader from "@/components/map-panel-header";

/** Top of the pane about a clicked point: close it, or see the place in the past. */
export default function MapPlaceHeader({
  closeLabel,
  onClose,
  onOpenHistory,
}: {
  closeLabel: string;
  onClose: () => void;
  /** Left out for a record without a place of its own. */
  onOpenHistory?: () => void;
}) {
  return (
    <MapPanelHeader
      title={onOpenHistory ? "Vieta kartē" : "Kartes objekts"}
      closeLabel={closeLabel}
      onClose={onClose}
    >
      {onOpenHistory && <MapHistoryShortcut onOpen={onOpenHistory} />}
    </MapPanelHeader>
  );
}
