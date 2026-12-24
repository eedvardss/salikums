import type { SelectOption } from "./select";

export type HistorySide = "left" | "right";
/** At most one of the two reference panels is open below the controls. */
export type HistoryPanel = "catalog" | "sources" | null;

/** What a site's sidebar controls of the time machine show and change. */
export type HistoryControlsProps = {
  compare: boolean;
  onCompareChange: (compare: boolean) => void;
  /** The maps offered for either side, and the ones chosen. */
  options: SelectOption[];
  left: string;
  right: string;
  onChoose: (id: string, side: HistorySide) => void;
  panel: HistoryPanel;
  onTogglePanel: (panel: HistoryPanel) => void;
  onClose: () => void;
};
