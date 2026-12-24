import { X } from "lucide-react";
import MapHistoryShortcut from "@/components/map-history-shortcut";

/** Top of the panel about a clicked point: close it, or see the place in the past. */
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
    <>
      <button
        className="map-panel-close"
        aria-label={closeLabel}
        onClick={onClose}
      >
        <X size={18} />
      </button>
      {onOpenHistory ? (
        <MapHistoryShortcut onOpen={onOpenHistory} />
      ) : (
        <span className="map-eyebrow">Informācija par vietu</span>
      )}
    </>
  );
}
