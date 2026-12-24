"use client";
import Link from "next/link";
import { ArrowUpRight, X } from "lucide-react";
import MapHistoryShortcut from "@/components/map-history-shortcut";
import MapSelectionDetails, {
  selectionLabels,
  SelectionLegalAddress,
  selectionTitle,
  type MapSelectionPanelProps,
} from "@shared/components/map-selection-details";

/** The searched address or company: legal address, place context, companies. */
export default function MapSelectionPanel(props: MapSelectionPanelProps) {
  const { selection, detail, error } = props;
  const company = selection.kind === "company";
  const labels = selectionLabels(selection);
  return (
    <section
      id="map-selection-details"
      className="map-detail-panel"
      hidden={props.hidden}
      aria-label={labels.panel}
      aria-busy={props.loading}
    >
      <button
        className="map-panel-close"
        aria-label={labels.close}
        onClick={props.onClose}
      >
        <X size={18} />
      </button>
      <span className="map-eyebrow">{company ? "Uzņēmums" : "Adrese"}</span>
      <h1>{selectionTitle(selection, detail)}</h1>
      {detail?.map_point && <MapHistoryShortcut onOpen={props.onOpenHistory} />}
      <SelectionLegalAddress selection={selection} detail={detail} />
      {error && (
        <p role="alert">
          {error} <button onClick={props.onRetry}>Mēģināt vēlreiz</button>
        </p>
      )}
      {detail && !detail.map_point && (
        <p>Oficiālo adreses punktu nevarējām apstiprināt.</p>
      )}
      {detail && company && (
        <Link className="map-profile-link" href={`/company/${selection.id}`}>
          Uzņēmuma profils <ArrowUpRight size={15} />
        </Link>
      )}
      <MapSelectionDetails {...props} />
    </section>
  );
}
