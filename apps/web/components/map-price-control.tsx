import MapPriceDetails from "@shared/components/map-price-details";
import type { MapPrices } from "@shared/components/use-map-prices";
import styles from "@design/map-prices.module.css";

/** The layer panel's price map section: its switch and, once on, the details. */
export default function MapPriceControl({ prices }: { prices: MapPrices }) {
  return (
    <section className="map-layer-group">
      <h3>Darījumu cenas</h3>
      <label className={styles.toggle}>
        <span>Cenu karte · €/m²</span>
        <input
          type="checkbox"
          checked={prices.enabled}
          onChange={(event) => prices.setEnabled(event.target.checked)}
        />
      </label>
      {prices.enabled && <MapPriceDetails prices={prices} />}
    </section>
  );
}
