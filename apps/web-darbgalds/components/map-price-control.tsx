import MapPriceDetails from "@shared/components/map-price-details";
import type { MapPrices } from "@shared/components/use-map-prices";

/** The price map in the layer list: its switch and, once on, the details. */
export default function MapPriceControl({ prices }: { prices: MapPrices }) {
  return (
    <div className="map-layer-option">
      <label>
        <input
          type="checkbox"
          checked={prices.enabled}
          onChange={(event) => prices.setEnabled(event.target.checked)}
        />
        <span className="map-layer-name">Cenu karte · €/m²</span>
      </label>
      {prices.enabled && <MapPriceDetails prices={prices} />}
    </div>
  );
}
