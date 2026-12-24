"use client";
import type { Map as MapLibreMap } from "maplibre-gl";
import MapCommunityLegend, {
  MapCommunitySource,
} from "@shared/components/map-community-legend";
import { MapGeorigaLegend, MapGeorigaSource } from "./map-georiga-legend";
import legendStyles from "./map-georiga.module.css";
import { MapInfoItem } from "@shared/components/map-info";
import MapLayerIcon from "./map-layer-icon";
import MapMobilityInfo from "@shared/components/map-mobility-info";
import {
  MapParcelLegend,
  MapParcelSource,
} from "@shared/components/map-parcel-lockers";
import { MapRuralLegend, MapRuralSource } from "@shared/components/map-rural";
import {
  MapWaterArrearsLegend,
  MapWaterArrearsName,
  MapWaterArrearsSource,
} from "@shared/components/map-water-arrears";
import { MAP_LAYERS } from "@shared/lib/map-catalog";
import { isCommunityLayer } from "@shared/lib/map-community";
import { isGeorigaLayer } from "@shared/lib/map-georiga";
import type { LayerData } from "@shared/lib/map-layer-data";
import {
  isMobilityLayer,
  mobilitySummary,
  TRANSIT_MODES,
  type MobilityMetadata,
} from "@shared/lib/map-mobility";
import { isParcelLayer } from "@shared/lib/map-parcel-lockers";
import { PLANNING_PALETTES } from "@shared/lib/map-planning-colors";
import { isRuralLayer } from "@shared/lib/map-rural";
import { isWaterArrearsLayer } from "@shared/lib/map-water-arrears";

const FOREST_VECTOR_DESCRIPTION =
  "VMD Meža valsts reģistra inventarizētās zemes visā Latvijā, tostarp mežaudzes, izcirtumi un purvi. Inventarizācija neapliecina pašreizējo koku segumu vai ciršanas atļauju.";
const RIGA_CENTER: [number, number] = [24.12, 56.96];

function fitBounds(
  map: MapLibreMap | null,
  [west, south, east, north]: [number, number, number, number],
) {
  map?.fitBounds(
    [
      [west, south],
      [east, north],
    ],
    { padding: 40, duration: 700, maxZoom: 12 },
  );
}

function TransitLegend({
  bounds,
  map,
}: {
  bounds: MobilityMetadata["bounds"];
  map: MapLibreMap | null;
}) {
  return (
    <div className="map-mobility-legend">
      <div>
        {TRANSIT_MODES.map((mode) => (
          <span key={mode.type}>
            <i style={{ background: mode.color }} aria-hidden="true" />
            {mode.label}
          </span>
        ))}
      </div>
      {bounds && (
        <button
          className="map-source-link"
          onClick={() => fitBounds(map, bounds)}
        >
          Rādīt Rīgas maršrutus ↗
        </button>
      )}
    </div>
  );
}

function PlanningLegend({ entries }: { entries: [string, string][] }) {
  return (
    <ul className={legendStyles.legend} aria-label="Apzīmējumi">
      {entries.map(([label, color]) => (
        <li key={label}>
          <i style={{ background: color }} aria-hidden="true" />
          {label}
        </li>
      ))}
    </ul>
  );
}

function HeatTariffLegend() {
  return (
    <div
      className="map-tariff-legend"
      aria-label="Siltuma tarifi, eiro par megavatstundu"
    >
      <div className="map-tariff-scale" aria-hidden="true" />
      <div>
        <span>&lt;70</span>
        <span>70–90</span>
        <span>90–110</span>
        <span>110–130</span>
        <span>130+</span>
      </div>
      <small>€/MWh · pelēks — nav datu</small>
    </div>
  );
}

type LayerDetailProps = {
  kind: string;
  map: MapLibreMap | null;
  data: LayerData;
};

/** What the colours and markers of a switched-on layer mean. */
function LayerLegend({ kind, map, data }: LayerDetailProps) {
  const mobilityMetadata = data.mobilityMetadata[kind];
  const locateCommunityLayer = () => {
    const bounds = data.communityMetadata[kind]?.bounds;
    if (bounds) fitBounds(map, bounds);
    else map?.easeTo({ center: RIGA_CENTER, zoom: 11, duration: 700 });
  };
  return (
    <>
      {isMobilityLayer(kind) && mobilityMetadata && (
        <p className="map-caption map-mobility-count">
          {mobilitySummary(mobilityMetadata)}
        </p>
      )}
      {kind === "publicTransport" && (
        <TransitLegend bounds={mobilityMetadata?.bounds} map={map} />
      )}
      {isCommunityLayer(kind) && (
        <MapCommunityLegend
          kind={kind}
          metadata={data.communityMetadata[kind]}
          onLocate={locateCommunityLayer}
        />
      )}
      {isParcelLayer(kind) && (
        <MapParcelLegend metadata={data.parcelMetadata} />
      )}
      {isRuralLayer(kind) && <MapRuralLegend kind={kind} />}
      {isWaterArrearsLayer(kind) && <MapWaterArrearsLegend />}
      {PLANNING_PALETTES[kind] && (
        <PlanningLegend entries={PLANNING_PALETTES[kind].legend} />
      )}
      {isGeorigaLayer(kind) && (
        <MapGeorigaLegend
          kind={kind}
          metadata={data.vectorMetadata[kind]}
          checked={!!data.vectorChecked}
          map={map}
        />
      )}
      {kind === "heatTariffs" && <HeatTariffLegend />}
    </>
  );
}

/** The layer's description and provenance, shown in the panel's info footer. */
function LayerSource({
  kind,
  zoom,
  data,
}: {
  kind: string;
  zoom: number;
  data: LayerData;
}) {
  const layer = MAP_LAYERS[kind];
  const forestVector = kind === "forestStands" && data.vectorOverlays.has(kind);
  const community = isCommunityLayer(kind);
  const mobility = isMobilityLayer(kind);
  const parcel = isParcelLayer(kind);
  const waterArrears = isWaterArrearsLayer(kind);
  const riga = isGeorigaLayer(kind);
  const describesOwnSource =
    mobility || community || parcel || riga || waterArrears;
  return (
    <MapInfoItem title={`${layer.label} · apzīmējumi un avots`} order={30}>
      <p>{forestVector ? FOREST_VECTOR_DESCRIPTION : layer.description}</p>
      {community && (
        <MapCommunitySource
          kind={kind}
          metadata={data.communityMetadata[kind]}
        />
      )}
      {mobility && (
        <MapMobilityInfo kind={kind} metadata={data.mobilityMetadata[kind]} />
      )}
      {parcel && <MapParcelSource metadata={data.parcelMetadata} />}
      {isRuralLayer(kind) && <MapRuralSource kind={kind} />}
      {waterArrears && <MapWaterArrearsSource />}
      {riga && (
        <MapGeorigaSource kind={kind} metadata={data.vectorMetadata[kind]} />
      )}
      {layer.legendUrl &&
        !forestVector &&
        (layer.group !== "Teritorijas plānojums" || zoom >= 13) && (
          <div className="map-layer-legend">
            <img
              src={layer.legendUrl}
              alt={`${layer.label}: apzīmējumi`}
              loading="lazy"
            />
          </div>
        )}
      {!describesOwnSource && (
        <a
          href={data.vectorMetadata[kind]?.sourceUrl ?? layer.sourceUrl}
          target="_blank"
          rel="noreferrer"
        >
          Datu avots ↗
        </a>
      )}
    </MapInfoItem>
  );
}

/** One overlay's checkbox; once on, also its status, legend and source. */
export default function MapLayerOption({
  kind,
  on,
  zoom,
  map,
  data,
  onToggle,
}: LayerDetailProps & {
  on: boolean;
  zoom: number;
  onToggle: (on: boolean) => void;
}) {
  const layer = MAP_LAYERS[kind];
  return (
    <div className="map-layer-option">
      <label>
        <input
          type="checkbox"
          checked={on}
          onChange={(event) => onToggle(event.target.checked)}
        />
        <MapLayerIcon kind={kind} />
        <span className="map-layer-name">
          {isWaterArrearsLayer(kind) ? <MapWaterArrearsName /> : layer.label}
        </span>
      </label>
      {on && zoom < layer.minzoom && (
        <p className="map-caption">Pietuvini karti, lai redzētu šo slāni.</p>
      )}
      {on && zoom >= layer.minzoom && data.status[kind] && (
        <p className="map-caption" role="status">
          {data.status[kind]}
        </p>
      )}
      {on && <LayerLegend kind={kind} map={map} data={data} />}
      {on && <LayerSource kind={kind} zoom={zoom} data={data} />}
    </div>
  );
}
