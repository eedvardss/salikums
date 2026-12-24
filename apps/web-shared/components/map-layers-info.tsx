import { MapInfoFooter, MapInfoItem } from "./map-info";

/** The end of the layer list: how far to trust the layers, and every source. */
export default function MapLayersInfo({
  onShowSources,
}: {
  onShowSources: () => void;
}) {
  return (
    <>
      <MapInfoItem title="Kartes dati · pārklājums un precizitāte" order={80}>
        <p>
          Slāņa tukša vieta nav apliecinājums, ka nav risku vai ierobežojumu.
          Mērījumi ir aptuveni. Kartes kontūras neaizstāj zemes robežu plānu.
        </p>
        <button
          type="button"
          className="map-source-link"
          onClick={onShowSources}
        >
          Visi kartes datu avoti ↗
        </button>
      </MapInfoItem>
      <MapInfoFooter />
    </>
  );
}
