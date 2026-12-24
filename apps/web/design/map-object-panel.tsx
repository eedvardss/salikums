"use client";
import { Fragment } from "react";
import { History, X } from "lucide-react";
import MapPropertyContext from "@/components/map-property-context";
import MapMobilityInfo from "@shared/components/map-mobility-info";
import { MapCommunitySource } from "@shared/components/map-community-legend";
import { MapGeorigaSource } from "@/components/map-georiga-legend";
import MapItemDetail from "@shared/components/map-item-detail";
import { MapRuralSource } from "@shared/components/map-rural";
import MapTransitResults from "@shared/components/map-transit-results";
import { MapInfoFooter, MapInfoItem } from "@shared/components/map-info";
import type { LayerData } from "@shared/lib/map-layer-data";
import { MAP_LAYERS, MAP_LAYER_KINDS } from "@shared/lib/map-catalog";
import type { LayerInspections } from "@shared/lib/map-click";
import { isCommunityLayer } from "@shared/lib/map-community";
import { isGeorigaLayer } from "@shared/lib/map-georiga";
import { isMobilityLayer } from "@shared/lib/map-mobility";
import { isRuralLayer } from "@shared/lib/map-rural";
import { isParcelLayer } from "@shared/lib/map-parcel-lockers";
import { isWaterArrearsLayer } from "@shared/lib/map-water-arrears";
import { MapParcelSource } from "@shared/components/map-parcel-lockers";
import { MapWaterArrearsSource } from "@shared/components/map-water-arrears";
import type { OverlayInspection } from "@shared/lib/map-overlays";
import type { PropertyFeature } from "@shared/lib/map-property-context";

type Point = { lng: number; lat: number };
const TARIFF_SOURCE_FACTS = ["SPRK publikācija", "VZD robežu versija"];
/** Shown in the tariff area's info item rather than in its record. */
const TARIFF_META_FACTS = [...TARIFF_SOURCE_FACTS, "Tarifa tvērums"];

export function MapHistoryShortcut({ onOpen }: { onOpen: () => void }) {
  return (
    <button className="map-history-shortcut" onClick={onOpen}>
      <History size={15} />
      Apskatīt vietas vēsturi
    </button>
  );
}

/** Cadastral and place analysis for a clicked point. */
export function MapPlacePanel({
  place,
  hidden,
  onClose,
  onOpenHistory,
  onPropertyChange,
}: {
  place: Point;
  hidden: boolean;
  onClose: () => void;
  onOpenHistory: () => void;
  onPropertyChange: (feature: PropertyFeature | null) => void;
}) {
  return (
    <section
      className="map-detail-panel map-place-panel"
      hidden={hidden}
      aria-label="Vietas analīze"
    >
      <button
        className="map-panel-close"
        aria-label="Aizvērt vietas analīzi"
        onClick={onClose}
      >
        <X size={18} />
      </button>
      <MapHistoryShortcut onOpen={onOpenHistory} />
      <MapPropertyContext point={place} onSelectionChange={onPropertyChange} />
      <MapInfoFooter
        title="Avoti un aprēķini"
        hint="Avoti, datumi, licences un oficiālie nosaukumi"
      />
    </section>
  );
}

function linkLabel(kind: string) {
  if (kind === "publicTransport") return "Atvērt kustības sarakstu ↗";
  if (isParcelLayer(kind)) return "Pārvadātāja vietne ↗";
  if (isGeorigaLayer(kind)) return "Vairāk informācijas ↗";
  return isMobilityLayer(kind)
    ? "Atvērt OpenStreetMap ↗"
    : "Atvērt dokumentu ↗";
}

function LayerResult({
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

/** Records of the enabled layers at a clicked point, plus its place analysis. */
export function MapObjectPanel({
  place,
  inspected,
  details,
  busy,
  error,
  data,
  hidden,
  onClose,
  onOpenHistory,
  onPropertyChange,
}: {
  place: Point | null;
  /** A click produced records, even if the layers were cleared since. */
  inspected: boolean;
  details: LayerInspections;
  busy: boolean;
  error: string;
  data: LayerData;
  hidden: boolean;
  onClose: () => void;
  onOpenHistory: () => void;
  onPropertyChange: (feature: PropertyFeature | null) => void;
}) {
  const found = Object.keys(details);
  // Transport and community records need no cadastral disclosure around them.
  const mobilityOnly =
    !place &&
    found.length > 0 &&
    found.every(
      (kind) =>
        isMobilityLayer(kind) || isCommunityLayer(kind) || isParcelLayer(kind),
    );
  const Details = mobilityOnly ? "div" : "details";
  return (
    <section
      className="map-detail-panel"
      hidden={hidden}
      aria-label="Informācija par vietu"
    >
      <button
        className="map-panel-close"
        aria-label="Aizvērt kadastra objektu"
        onClick={onClose}
      >
        <X size={18} />
      </button>
      {place ? (
        <>
          <MapHistoryShortcut onOpen={onOpenHistory} />
          <MapPropertyContext
            point={place}
            onSelectionChange={onPropertyChange}
          />
        </>
      ) : (
        <span className="map-eyebrow">Informācija par vietu</span>
      )}
      <Details
        className="map-legacy"
        {...(!mobilityOnly ? { open: !place } : {})}
      >
        {!mobilityOnly && <summary>Kadastra un slāņu dati</summary>}
        {busy && <p role="status">Ielādē objekta datus…</p>}
        {error && <p role="alert">{error}</p>}
        {MAP_LAYER_KINDS.filter((kind) => details[kind]).map((kind) => (
          <LayerResult
            key={kind}
            kind={kind}
            result={details[kind]!}
            data={data}
          />
        ))}
        {inspected && !busy && !found.length && !error && (
          <p>Šajā punktā ieslēgtajos slāņos objekts nav atrasts.</p>
        )}
        {!mobilityOnly && (
          <p className="map-caption">
            Avota dati var būt senāki par aktuālo situāciju. Kontūras neaizstāj
            robežu plānu.
          </p>
        )}
      </Details>
      <MapInfoFooter />
    </section>
  );
}
