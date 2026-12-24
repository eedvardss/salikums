import type { ReactNode } from "react";
import { X } from "lucide-react";
import PaneHeader from "./workbench/pane-header";

/** The heading of a tool or a picked object in the map's right pane, with its close button. */
export default function MapPanelHeader({
  title,
  closeLabel,
  onClose,
  children,
}: {
  title: ReactNode;
  closeLabel: string;
  onClose: () => void;
  children?: ReactNode;
}) {
  return (
    <PaneHeader level={2} title={title}>
      {children}
      <button
        type="button"
        className="map-panel-close"
        aria-label={closeLabel}
        title={closeLabel}
        onClick={onClose}
      >
        <X size={18} aria-hidden="true" />
      </button>
    </PaneHeader>
  );
}
