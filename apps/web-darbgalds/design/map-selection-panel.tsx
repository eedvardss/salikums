"use client";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import MapHistoryShortcut from "@/components/map-history-shortcut";
import MapPanelHeader from "@/components/map-panel-header";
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
      <MapPanelHeader
        title={selectionTitle(selection, detail)}
        closeLabel={labels.close}
        onClose={props.onClose}
      />
      {detail && (company || detail.map_point) && (
        <div className="map-actions">
          {company && (
            <Link className="text-action" href={`/company/${selection.id}`}>
              Uzņēmuma lapa <ArrowUpRight size={16} aria-hidden="true" />
            </Link>
          )}
          {detail.map_point && (
            <MapHistoryShortcut onOpen={props.onOpenHistory} />
          )}
        </div>
      )}
      <SelectionLegalAddress selection={selection} detail={detail} />
      {error && (
        <p role="alert">
          {error}{" "}
          <button type="button" className="text-button" onClick={props.onRetry}>
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      {detail && !detail.map_point && (
        <p className="map-caption">
          Oficiālo adreses punktu nevarējām apstiprināt.
        </p>
      )}
      <MapSelectionDetails {...props} />
    </section>
  );
}
