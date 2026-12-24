"use client";
import {
  CELL_SIZE_TEXT,
  formatWhole,
  PRICE_BREAKS,
  PRICE_COLORS,
  PRICE_KINDS,
  type PriceData,
  type PriceKind,
} from "@shared/lib/map-prices";
import { MapInfoItem } from "@shared/components/map-info";
import styles from "./map-prices.module.css";

function PriceScale({ breaks }: { breaks: number[] }) {
  const lowest = formatWhole(breaks[0]);
  const highest = formatWhole(breaks[breaks.length - 1]);
  const rangeLabel = (index: number) => {
    if (index === 0) return `< ${lowest} €/m²`;
    if (index === breaks.length) return `≥ ${highest} €/m²`;
    return `${formatWhole(breaks[index - 1])}–${formatWhole(breaks[index])} €/m²`;
  };
  return (
    <>
      <div className={styles.scale} aria-label="Cenu skala">
        {PRICE_COLORS.map((color, index) => (
          <i
            key={color}
            title={rangeLabel(index)}
            style={{ background: color }}
          />
        ))}
      </div>
      <div className={styles.labels}>
        <span>&lt; {lowest}</span>
        <span>€/m²</span>
        <span>≥ {highest}</span>
      </div>
    </>
  );
}

function PriceMethod({ metadata }: { metadata: PriceData["metadata"] }) {
  return (
    <MapInfoItem title="Cenu karte · atlase un aprēķins" order={75}>
      <p>
        Reģistrētu pirkumu cenas mediāna par pārdoto platību. Tikai pilnas
        īpašumtiesības un viens objekts; mājām — viena dzīvojamā māja ar vienu
        zemesgabalu. Dublikāti un pretrunīgi ieraksti izslēgti.
      </p>
      <p>
        Mājas cena ietver arī zemi, bet €/m² dalītājs ir mājas platība. Zemes
        darījumi ietver dažādus lietošanas mērķus. Nav konkrēta īpašuma
        vērtējums.
      </p>
      <p>
        Šūnas ar mazāk nekā pieciem darījumiem nav iekrāsotas. Krāsa neapraksta
        katru īpašumu šūnā. Visos tuvinājumos izmantotas vienas un tās pašas 1 ×
        1 km šūnas.
      </p>
      <p>
        {formatWhole(metadata.saleCount)} ģeogrāfiski piesaistīti darījumi
        vietējā kopijā. Avots atjaunots:{" "}
        {metadata.source.modifiedAt?.slice(0, 10)}. Kopija sagatavota:{" "}
        {metadata.generatedAt.slice(0, 10)}.
      </p>
      <a href={metadata.source.url} target="_blank" rel="noreferrer">
        VZD · CC BY 4.0 ↗
      </a>
    </MapInfoItem>
  );
}

/** The layer panel's price map section: switch, property kind, scale and method. */
export default function MapPriceControl({
  enabled,
  kind,
  data,
  status,
  onEnabledChange,
  onKindChange,
  onRetry,
}: {
  enabled: boolean;
  kind: PriceKind;
  /** The cells on the map; the previous kind's while a new one loads. */
  data: PriceData | null;
  status: string;
  onEnabledChange: (enabled: boolean) => void;
  onKindChange: (kind: PriceKind) => void;
  /** Set once loading failed. */
  onRetry?: () => void;
}) {
  return (
    <section className="map-layer-group">
      <h3>Darījumu cenas</h3>
      <label className={styles.toggle}>
        <span>Cenu karte · €/m²</span>
        <input
          type="checkbox"
          checked={enabled}
          onChange={(event) => onEnabledChange(event.target.checked)}
        />
      </label>
      {enabled && (
        <div className={styles.body}>
          <div
            className={styles.tabs}
            role="group"
            aria-label="Cenu kartes īpašuma veids"
          >
            {(Object.keys(PRICE_KINDS) as PriceKind[]).map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={kind === value}
                onClick={() => onKindChange(value)}
              >
                {PRICE_KINDS[value]}
              </button>
            ))}
          </div>
          {status && (
            <p className="map-caption" role="status">
              {status}
              {onRetry && (
                <>
                  {" "}
                  <button onClick={onRetry}>Mēģināt vēlreiz</button>
                </>
              )}
            </p>
          )}
          {data && (
            <>
              <PriceScale breaks={PRICE_BREAKS[data.metadata.kind]} />
              <p className="map-caption">
                {CELL_SIZE_TEXT} · vismaz 5 darījumi
              </p>
              <p className={styles.period}>
                {data.metadata.fromDate} — {data.metadata.toDate}
              </p>
              <PriceMethod metadata={data.metadata} />
            </>
          )}
        </div>
      )}
    </section>
  );
}
