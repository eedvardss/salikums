import { History } from "lucide-react";

/** Opens the time machine at the place on show. */
export default function MapHistoryShortcut({ onOpen }: { onOpen: () => void }) {
  return (
    <button className="map-history-shortcut" onClick={onOpen}>
      <History size={15} />
      Apskatīt vietas vēsturi
    </button>
  );
}
