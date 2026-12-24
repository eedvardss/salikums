import OtherDesignLink from "@shared/components/other-design-link";
import MapSourceNotes from "@shared/components/map-source-notes";

/** Sidebar panel with the source of every map layer. */
export default function MapSourcesPanel({
  vectorCadastre,
}: {
  vectorCadastre: boolean;
}) {
  return (
    <section className="map-sources-panel">
      <h2>Dati un avoti</h2>
      <MapSourceNotes vectorCadastre={vectorCadastre} />
      <OtherDesignLink>Darbgalda dizains</OtherDesignLink>
    </section>
  );
}
