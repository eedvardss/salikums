"use client";
import { ArrowLeft } from "lucide-react";
import type { MapSelection } from "@shared/lib/map-url-state";
import type { AddressDetail } from "@shared/components/use-map-selection";

/** The selected company or address's name, as far as its details are loaded. */
function selectionTitle(selection: MapSelection, detail: AddressDetail | null) {
  return selection.kind === "company"
    ? detail?.company?.name || selection.id
    : detail?.address?.label || selection.id;
}

/** Leads back from a tool panel to the selected company or address. */
export default function MapSelectionContext({
  selection,
  detail,
  onClick,
}: {
  selection: MapSelection;
  detail: AddressDetail | null;
  onClick: () => void;
}) {
  const noun = selection.kind === "company" ? "uzņēmuma" : "adreses";
  const title = selectionTitle(selection, detail);
  return (
    <button
      className="map-selection-context"
      aria-label={`Atgriezties pie ${noun}: ${title}`}
      aria-controls="map-selection-details"
      onClick={onClick}
    >
      <ArrowLeft size={17} aria-hidden="true" />
      <span>
        <small>Atpakaļ pie {noun}</small>
        <strong>{title}</strong>
      </span>
    </button>
  );
}
