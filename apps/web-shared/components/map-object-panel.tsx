"use client";
import MapPlaceHeader from "@design/map-place-header";
import { MapInfoFooter } from "./map-info";
import MapLayerRecords from "./map-layer-records";
import MapPropertyContext from "./map-property-context";
import { MAP_LAYER_KINDS } from "../lib/map-catalog";
import type { LayerInspections } from "../lib/map-click";
import { isCommunityLayer } from "../lib/map-community";
import type { LayerData } from "../lib/map-layer-data";
import { isMobilityLayer } from "../lib/map-mobility";
import { isParcelLayer } from "../lib/map-parcel-lockers";
import type { PropertyFeature } from "../lib/map-property-context";

type Point = { lng: number; lat: number };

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
      <MapPlaceHeader
        closeLabel="Aizvērt vietas analīzi"
        onClose={onClose}
        onOpenHistory={onOpenHistory}
      />
      <MapPropertyContext point={place} onSelectionChange={onPropertyChange} />
      <MapInfoFooter
        title="Avoti un aprēķini"
        hint="Avoti, datumi, licences un oficiālie nosaukumi"
      />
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
      <MapPlaceHeader
        closeLabel="Aizvērt kadastra objektu"
        onClose={onClose}
        onOpenHistory={place ? onOpenHistory : undefined}
      />
      {place && (
        <MapPropertyContext
          point={place}
          onSelectionChange={onPropertyChange}
        />
      )}
      <Details
        className="map-records"
        {...(!mobilityOnly ? { open: !place } : {})}
      >
        {!mobilityOnly && <summary>Kadastra un slāņu dati</summary>}
        {busy && <p role="status">Ielādē objekta datus…</p>}
        {error && <p role="alert">{error}</p>}
        {MAP_LAYER_KINDS.filter((kind) => details[kind]).map((kind) => (
          <MapLayerRecords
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
