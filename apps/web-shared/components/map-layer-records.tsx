import { Fragment } from "react";
import { MapCommunitySource } from "./map-community-legend";
import { MapGeorigaSource } from "./map-georiga-legend";
import { MapInfoItem } from "./map-info";
import MapItemDetail from "./map-item-detail";
import MapMobilityInfo from "./map-mobility-info";
import { MapParcelSource } from "./map-parcel-lockers";
import { MapRuralSource } from "./map-rural";
import MapTransitResults from "./map-transit-results";
import { MapWaterArrearsSource } from "./map-water-arrears";
import { MAP_LAYERS } from "../lib/map-catalog";
import { isCommunityLayer } from "../lib/map-community";
import { isGeorigaLayer } from "../lib/map-georiga";
import type { LayerData } from "../lib/map-layer-data";
import { isMobilityLayer } from "../lib/map-mobility";
import type { OverlayInspection } from "../lib/map-overlays";
import { isParcelLayer } from "../lib/map-parcel-lockers";
import { isRuralLayer } from "../lib/map-rural";
import { isWaterArrearsLayer } from "../lib/map-water-arrears";

const TARIFF_SOURCE_FACTS = ["SPRK publikācija", "VZD robežu versija"];
/** Shown in the tariff area's info item rather than in its record. */
const TARIFF_META_FACTS = [...TARIFF_SOURCE_FACTS, "Tarifa tvērums"];

function linkLabel(kind: string) {
  if (kind === "publicTransport") return "Atvērt kustības sarakstu ↗";
  if (isParcelLayer(kind)) return "Pārvadātāja vietne ↗";
  if (isGeorigaLayer(kind)) return "Vairāk informācijas ↗";
  return isMobilityLayer(kind)
    ? "Atvērt OpenStreetMap ↗"
    : "Atvērt dokumentu ↗";
}

/** What one switched-on layer holds at the clicked point, with its source. */
export default function MapLayerRecords({
  kind,
  result,
  data,
}: {
  kind: string;
  result: OverlayInspection;
  data: LayerData;
}) {
  const layer = MAP_LAYERS[kind];
  const mobility = isMobilityLayer(kind);
  const community = isCommunityLayer(kind);
  const parcel = isParcelLayer(kind);
  const waterArrears = isWaterArrearsLayer(kind);
  return (
    <section className="map-object-section">
      <h2>{layer.label}</h2>
      {kind === "heatTariffs" && result.items.length === 1 && (
        <p className="map-caption">
          Nav droši piesaistītu tarifu datu. Tas nenozīmē, ka nav centralizētās
          apkures.
        </p>
      )}
      {kind === "publicTransport" && result.items.length ? (
        <MapTransitResults items={result.items} />
      ) : result.items.length ? (
        result.items.map((item) => (
          <div key={item.id} className="map-planning-record">
            {(!mobility || item.title !== layer.label) && <h3>{item.title}</h3>}
            <dl className="map-object-facts">
              {item.facts
                .filter(
                  (fact) =>
                    kind !== "heatTariffs" ||
                    !TARIFF_META_FACTS.includes(fact.label),
                )
                .map((fact) => (
                  <Fragment key={fact.label}>
                    <dt>{fact.label}</dt>
                    <dd>{fact.value}</dd>
                  </Fragment>
                ))}
            </dl>
            {item.detail && <MapItemDetail detail={item.detail} />}
            {item.url && (
              <a
                className="map-source-link"
                href={item.url}
                target="_blank"
                rel="noreferrer"
              >
                {linkLabel(kind)}
              </a>
            )}
          </div>
        ))
      ) : (
        <p className="map-caption">
          Šajā kartes punktā avots ierakstus neatgrieza.
        </p>
      )}
      {result.limited && (
        <p className="map-caption">
          Parādīta daļa ierakstu. Pilnu informāciju pārbaudi avotā.
        </p>
      )}
      {community && (
        <MapInfoItem title={`${layer.label} · avots un precizitāte`} order={70}>
          <p>{layer.description}</p>
          <MapCommunitySource
            kind={kind}
            metadata={data.communityMetadata[kind]}
          />
        </MapInfoItem>
      )}
      {mobility && (
        <MapInfoItem title={`${layer.label} · avots un aktualitāte`} order={70}>
          <p>{layer.description}</p>
          <MapMobilityInfo kind={kind} metadata={data.mobilityMetadata[kind]} />
        </MapInfoItem>
      )}
      {parcel && (
        <MapInfoItem title={`${layer.label} · avoti un aktualitāte`} order={70}>
          <p>{layer.description}</p>
          <MapParcelSource metadata={data.parcelMetadata} />
        </MapInfoItem>
      )}
      {waterArrears && (
        <MapInfoItem title={`${layer.label} · avots un tvērums`} order={70}>
          <p>{layer.description}</p>
          <MapWaterArrearsSource />
        </MapInfoItem>
      )}
      {isRuralLayer(kind) && (
        <MapInfoItem title={`${layer.label} · avots`} order={70}>
          <p>{layer.description}</p>
          <MapRuralSource kind={kind} />
        </MapInfoItem>
      )}
      {isGeorigaLayer(kind) && (
        <MapInfoItem title={`${layer.label} · avots un aktualitāte`} order={70}>
          <p>{layer.description}</p>
          <MapGeorigaSource kind={kind} metadata={data.vectorMetadata[kind]} />
        </MapInfoItem>
      )}
      {kind === "heatTariffs" && (
        <MapInfoItem
          title="Siltuma tarifi · teritorijas un krāsu skala"
          order={70}
        >
          <p>{layer.description}</p>
          {result.items[0]?.facts
            .filter((fact) => TARIFF_SOURCE_FACTS.includes(fact.label))
            .map((fact) => (
              <p key={fact.label}>
                {fact.label}: {fact.value}
              </p>
            ))}
          <a
            href="https://data.gov.lv/dati/dataset/varis-atvertie-dati/resource/b643b1b3-223f-4394-9beb-18524f8b0b82"
            target="_blank"
            rel="noreferrer"
          >
            Teritoriju robežas · VZD ↗
          </a>
        </MapInfoItem>
      )}
      {!mobility && !community && !parcel && !waterArrears && (
        <a
          className="map-source-link"
          href={data.vectorMetadata[kind]?.sourceUrl ?? layer.sourceUrl}
          target="_blank"
          rel="noreferrer"
        >
          Datu avots ↗
        </a>
      )}
    </section>
  );
}
