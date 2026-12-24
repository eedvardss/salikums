import { History } from "lucide-react";

/** Opens the time machine at the place on show. */
export default function MapHistoryShortcut({ onOpen }: { onOpen: () => void }) {
  return (
    <button type="button" className="text-action" onClick={onOpen}>
      <History size={16} aria-hidden="true" />
      Vietas vēsture
    </button>
  );
}
