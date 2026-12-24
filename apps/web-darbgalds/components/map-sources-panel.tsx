import MapPanelHeader from "./map-panel-header";
import MapSourceNotes from "@shared/components/map-source-notes";

/** The source of every map layer, in the right pane. */
export default function MapSourcesPanel({
  vectorCadastre,
  onClose,
}: {
  vectorCadastre: boolean;
  onClose: () => void;
}) {
  return (
    <section className="map-sources-panel">
      <MapPanelHeader
        title="Dati un avoti"
        closeLabel="Aizvērt avotus"
        onClose={onClose}
      />
      <MapSourceNotes vectorCadastre={vectorCadastre} />
    </section>
  );
}
