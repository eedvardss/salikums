"use client";
import { useState, type ReactNode } from "react";
import { MapPin } from "lucide-react";
import type { Map as MapLibreMap } from "maplibre-gl";
import MapHoverSurface from "./map-hover-surface";
import MapLayerIcon from "./map-layer-icon";
import MapInternetControl from "./map-internet-control";
import MapNoiseControl from "./map-noise-control";
import MapMobilityInfo from "./map-mobility-info";
import MapCommunityLegend, { MapCommunitySource } from "./map-community-legend";
import { MapParcelLegend, MapParcelSource } from "./map-parcel-lockers";
import {
  MapWaterArrearsLegend,
  MapWaterArrearsName,
  MapWaterArrearsSource,
} from "./map-water-arrears";
import {
  MapGeorigaLegend,
  MapGeorigaNoiseControl,
  MapGeorigaSource,
} from "./map-georiga-legend";
import { MapInfoFooter, MapInfoItem, MapInfoProvider } from "./map-info";
import {
  MAP_LAYERS,
  MAP_LAYER_GROUPS,
  MAP_LAYER_KINDS,
  isRigaLayer,
} from "@/lib/map-catalog";
import { isCommunityLayer, type CommunityMetadata } from "@/lib/map-community";
import {
  GEORIGA_NOISE,
  GEORIGA_NOISE_KINDS,
  isGeorigaLayer,
} from "@/lib/map-georiga";
import { PHOTO_MAP } from "@/lib/map-imagery";
import { isParcelLayer, type ParcelMetadata } from "@/lib/map-parcel-lockers";
import { isRuralLayer } from "@/lib/map-rural";
import { isWaterArrearsLayer } from "@/lib/map-water-arrears";
import { MapRuralLegend, MapRuralSource } from "./map-rural";
import { PLANNING_PALETTES } from "@/lib/map-planning-colors";
import legendStyles from "./map-georiga.module.css";
import { INTERNET_KINDS } from "@/lib/map-internet";
import {
  isMobilityLayer,
  mobilitySummary,
  TRANSIT_MODES,
  type MobilityMetadata,
} from "@/lib/map-mobility";
import { RIGA_NOISE_KINDS, RIGA_NOISE_SOURCES } from "@/lib/map-noise";
import {
  GEORIGA_PAGES,
  type BuildingModel,
  type Buildings3dStatus,
} from "@/lib/map-georiga-3d";
import type { RealityStatus } from "@/lib/map-reality";
import styles from "./map-buildings-3d.module.css";
import type { VectorLayer } from "@/lib/map-vector-overlays";

export type Overlays = Partial<Record<string, boolean>>;
export type LayerData = {
  status: Record<string, string>;
  communityMetadata: Record<string, CommunityMetadata>;
  mobilityMetadata: Record<string, MobilityMetadata>;
  parcelMetadata?: ParcelMetadata;
  vectorOverlays: Set<string>;
  vectorMetadata: Record<string, VectorLayer>;
  /** Every local vector manifest has answered (available or not). */
  vectorChecked?: boolean;
};

const REALITY_STATUS: Record<RealityStatus, string> = {
  off: "",
  zoom: "3D fotomodelis · tuvini karti",
  outside: "Šeit pieejamas vienkāršotas 3D ēkas",
  loading: "Ielādē 3D fotomodeli…",
  ready: "3D fotomodelis · GEO RĪGA",
  error: "3D fotomodelis nav pieejams — rāda vienkāršotas ēkas",
};
const MODEL_STATUS: Record<
  Exclude<BuildingModel, "auto">,
  Record<Buildings3dStatus, string>
> = {
  lod2: {
    off: "",
    zoom: "Ēkas 3D (LOD2) · tuvini karti",
    outside: "Ārpus Rīgas rāda vienkāršotas 3D ēkas",
    loading: "Ielādē GEO RĪGA LOD2 ēkas…",
    ready: "Ēkas 3D (LOD2) · GEO RĪGA · klikšķis uz ēkas rāda augstumu",
    error: "LOD2 ēkas nav pieejamas — rāda vienkāršotas ēkas",
    missing:
      "LOD2 ēku modelis šajā serverī vēl nav sagatavots — rāda vienkāršotas ēkas",
  },
  lod1: {
    off: "",
    zoom: "Ēkas 3D (LOD1) · tuvini karti",
    outside: "Ārpus Rīgas rāda vienkāršotas 3D ēkas",
    loading: "Ielādē GEO RĪGA LOD1 ēkas…",
    ready: "Ēkas 3D (LOD1) · GEO RĪGA · klikšķis uz ēkas rāda augstumu",
    error: "LOD1 ēkas nav pieejamas — rāda vienkāršotas ēkas",
    missing:
      "LOD1 ēku modelis šajā serverī vēl nav sagatavots — rāda vienkāršotas ēkas",
  },
};
const MODEL_INFO: Record<Exclude<BuildingModel, "auto">, string> = {
  lod2: "Rīgas apkaimju LOD2 modeļi: ēku apjomi ar jumtu formām. Vēsturiskajam centram, tā aizsardzības zonai un 13 apbūves teritorijām no 2022. gada, pārējai pilsētai no LĢIA 2021. gada aerolāzerskenēšanas. Kartē ēkas novietotas uz plakanas zemes; augstumi un laukumi popupā aprēķināti no modeļa ģeometrijas. Tuvāk par mērogu ~1:20 000 parādās vienkāršoti bloki, pietuvinot — jumti.",
  lod1: "Rīgas LOD1 modelis: ēku kontūras ar plakanu jumtu maksimālajā augstumā (publicētais BLDGHEIGHT), no LĢIA 2021. gada aerolāzerskenēšanas. Vieglāks par LOD2; ēkas novietotas uz plakanas zemes.",
};
const FOREST_VECTOR_DESCRIPTION =
  "VMD Meža valsts reģistra inventarizētās zemes visā Latvijā, tostarp mežaudzes, izcirtumi un purvi. Inventarizācija neapliecina pašreizējo koku segumu vai ciršanas atļauju.";
const RIGA_CENTER: [number, number] = [24.12, 56.96];
const PRICE_SEARCH_TEXT = "cenu karte darījumu cenas price";
const NOISE_SEARCH_TEXT = `${RIGA_NOISE_SOURCES.map((source) => source.label).join(" ")} nakts diennakts troksnis`;
const GEORIGA_NOISE_SEARCH_TEXT = `troksnis citi periodi ${GEORIGA_NOISE.map((item) => item.label).join(" ")} GEO RĪGA`;
const GEORIGA_NOISE_ENTRY = GEORIGA_NOISE[0].kind;

const lower = (text: string) => text.toLocaleLowerCase("lv");
/** Riga noise and internet variants are chosen inside their one control. */
const listed = (kind: string) =>
  (!RIGA_NOISE_KINDS.some((noise) => noise === kind) || kind === "noiseRiga") &&
  (!GEORIGA_NOISE_KINDS.includes(kind) || kind === GEORIGA_NOISE_ENTRY) &&
  (!INTERNET_KINDS.some((item) => item === kind) ||
    kind === "internetCoverage");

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

function LayerOption({
  kind,
  map,
  zoom,
  data,
  overlays,
  onToggle,
}: {
  kind: string;
  map: MapLibreMap | null;
  zoom: number;
  data: LayerData;
  overlays: Overlays;
  onToggle: (kind: string, on: boolean) => void;
}) {
  const layer = MAP_LAYERS[kind];
  const on = !!overlays[kind];
  const community = isCommunityLayer(kind);
  const mobility = isMobilityLayer(kind);
  const parcel = isParcelLayer(kind);
  const rural = isRuralLayer(kind);
  const mobilityMetadata = data.mobilityMetadata[kind];
  const forestVector = kind === "forestStands" && data.vectorOverlays.has(kind);
  const riga = isGeorigaLayer(kind);
  const waterArrears = isWaterArrearsLayer(kind);
  return (
    <div className="map-layer-option">
      <label>
        <input
          type="checkbox"
          checked={on}
          onChange={(event) => onToggle(kind, event.target.checked)}
        />
        <MapLayerIcon kind={kind} />
        <span className="map-layer-name">
          {waterArrears ? <MapWaterArrearsName /> : layer.label}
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
      {mobility && on && mobilityMetadata && (
        <p className="map-caption map-mobility-count">
          {mobilitySummary(mobilityMetadata)}
        </p>
      )}
      {kind === "publicTransport" && on && (
        <div className="map-mobility-legend">
          <div>
            {TRANSIT_MODES.map((mode) => (
              <span key={mode.type}>
                <i style={{ background: mode.color }} aria-hidden="true" />
                {mode.label}
              </span>
            ))}
          </div>
          {mobilityMetadata?.bounds && (
            <button
              className="map-source-link"
              onClick={() => fitBounds(map, mobilityMetadata.bounds!)}
            >
              Rādīt Rīgas maršrutus ↗
            </button>
          )}
        </div>
      )}
      {community && on && (
        <MapCommunityLegend
          kind={kind}
          metadata={data.communityMetadata[kind]}
          onLocate={() => {
            const bounds = data.communityMetadata[kind]?.bounds;
            if (bounds) fitBounds(map, bounds);
            else map?.easeTo({ center: RIGA_CENTER, zoom: 11, duration: 700 });
          }}
        />
      )}
      {parcel && on && <MapParcelLegend metadata={data.parcelMetadata} />}
      {rural && on && <MapRuralLegend kind={kind} />}
      {waterArrears && on && <MapWaterArrearsLegend />}
      {on && PLANNING_PALETTES[kind] && (
        <ul className={legendStyles.legend} aria-label="Apzīmējumi">
          {PLANNING_PALETTES[kind].legend.map(([label, color]) => (
            <li key={label}>
              <i style={{ background: color }} aria-hidden="true" />
              {label}
            </li>
          ))}
        </ul>
      )}
      {riga && on && (
        <MapGeorigaLegend
          kind={kind}
          metadata={data.vectorMetadata[kind]}
          checked={!!data.vectorChecked}
          map={map}
        />
      )}
      {kind === "heatTariffs" && on && (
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
      )}
      {on && (
        <MapInfoItem title={`${layer.label} · apzīmējumi un avots`} order={30}>
          <p>{forestVector ? FOREST_VECTOR_DESCRIPTION : layer.description}</p>
          {community && (
            <MapCommunitySource
              kind={kind}
              metadata={data.communityMetadata[kind]}
            />
          )}
          {mobility && (
            <MapMobilityInfo kind={kind} metadata={mobilityMetadata} />
          )}
          {parcel && <MapParcelSource metadata={data.parcelMetadata} />}
          {rural && <MapRuralSource kind={kind} />}
          {waterArrears && <MapWaterArrearsSource />}
          {riga && (
            <MapGeorigaSource
              kind={kind}
              metadata={data.vectorMetadata[kind]}
            />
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
          {!mobility && !community && !parcel && !riga && !waterArrears && (
            <a
              href={data.vectorMetadata[kind]?.sourceUrl ?? layer.sourceUrl}
              target="_blank"
              rel="noreferrer"
            >
              Datu avots ↗
            </a>
          )}
        </MapInfoItem>
      )}
    </div>
  );
}

export default function MapLayerPanel({
  map,
  zoom,
  photo,
  buildings3d,
  parcels,
  buildings,
  overlays,
  query,
  error,
  realityStatus,
  buildingModel,
  buildingsStatus,
  onBuildingModelChange,
  priceControl,
  data,
  canClear,
  onPhotoChange,
  onBuildings3dChange,
  onParcelsChange,
  onBuildingsChange,
  onOverlaysChange,
  onQueryChange,
  onClear,
  onShowSources,
}: {
  map: MapLibreMap | null;
  zoom: number;
  photo: boolean;
  buildings3d: boolean;
  parcels: boolean;
  buildings: boolean;
  overlays: Overlays;
  query: string;
  error: string;
  realityStatus: RealityStatus;
  buildingModel: BuildingModel;
  buildingsStatus: Buildings3dStatus;
  onBuildingModelChange: (model: BuildingModel) => void;
  priceControl: ReactNode;
  data: LayerData;
  canClear: boolean;
  onPhotoChange: (photo: boolean) => void;
  onBuildings3dChange: (on: boolean) => void;
  onParcelsChange: (on: boolean) => void;
  onBuildingsChange: (on: boolean) => void;
  /** Internet speed variants are switched without clearing a layer error. */
  onOverlaysChange: (next: Overlays, clearError?: boolean) => void;
  onQueryChange: (query: string) => void;
  onClear: () => void;
  onShowSources: () => void;
}) {
  const [pendingPhoto, setPendingPhoto] = useState<boolean | null>(null);
  const shownPhoto = pendingPhoto ?? photo;
  function chooseBase(next: boolean) {
    setPendingPhoto(next);
    // Swapping the map style blocks the main thread for a moment; start the pill's
    // slide first so it is already running on the compositor when that happens.
    requestAnimationFrame(() =>
      requestAnimationFrame(() => {
        onPhotoChange(next);
        setPendingPhoto(null);
      }),
    );
  }
  const search = lower(query);
  const matches = (group: string, riga: boolean) =>
    MAP_LAYER_KINDS.filter(
      (kind) =>
        listed(kind) &&
        isRigaLayer(kind) === riga &&
        MAP_LAYERS[kind].group === group &&
        lower(
          `${MAP_LAYERS[kind].label} ${group} ${kind === "noiseRiga" ? NOISE_SEARCH_TEXT : ""} ${kind === GEORIGA_NOISE_ENTRY ? GEORIGA_NOISE_SEARCH_TEXT : ""} ${riga ? "Rīga Rīgā GEO RĪGA" : ""}`,
        ).includes(search),
    );
  // The city's own registers (apkaimes, borders, municipal land) lead the Rīga section.
  const rigaGroups = [
    "Pašvaldība",
    ...MAP_LAYER_GROUPS.filter((g) => g !== "Pašvaldība"),
  ]
    .map((group) => [group, matches(group, true)] as const)
    .filter(([, kinds]) => kinds.length);
  const option = (kind: string) =>
    kind === "internetCoverage" ? (
      <MapInternetControl
        key={kind}
        layers={overlays}
        onChange={(next) => onOverlaysChange(next, false)}
      />
    ) : kind === GEORIGA_NOISE_ENTRY ? (
      <MapGeorigaNoiseControl
        key={kind}
        layers={overlays}
        metadata={data.vectorMetadata}
        checked={!!data.vectorChecked}
        zoom={zoom}
        map={map}
        onChange={(next) => onOverlaysChange(next)}
      />
    ) : kind === "noiseRiga" ? (
      <MapNoiseControl
        key={kind}
        layers={overlays}
        onChange={(next) => onOverlaysChange(next)}
      />
    ) : (
      <LayerOption
        key={kind}
        kind={kind}
        map={map}
        zoom={zoom}
        data={data}
        overlays={overlays}
        onToggle={(kind, on) => onOverlaysChange({ ...overlays, [kind]: on })}
      />
    );
  return (
    <MapInfoProvider>
      <div className="map-layer-panel map-layer-frame">
        <MapHoverSurface className="map-layer-scroll">
          <div className="map-layer-heading">
            <h2>Kartes slāņi</h2>
            <button
              type="button"
              className="map-clear-layers"
              disabled={!canClear}
              onClick={onClear}
            >
              Notīrīt slāņus
            </button>
          </div>
          {error && <p role="alert">{error}</p>}
          <h3>Kartes skats</h3>
          <MapHoverSurface
            selectionKey={shownPhoto ? "photo" : "streets"}
            className="map-base-options"
            aria-label="Kartes fons"
          >
            <button
              aria-pressed={!shownPhoto}
              onClick={() => chooseBase(false)}
            >
              <MapLayerIcon kind="streets" /> Ielu karte
            </button>
            <button aria-pressed={shownPhoto} onClick={() => chooseBase(true)}>
              <MapLayerIcon kind="photo" /> Foto karte
            </button>
          </MapHoverSurface>
          {photo && buildings3d && buildingModel === "auto" && (
            <>
              <p className="map-reality-status" role="status">
                {REALITY_STATUS[realityStatus]}
              </p>
              <MapInfoItem
                title="3D fotomodelis · avots un detalizācija"
                order={11}
              >
                <p>
                  GEO RĪGA realitātes modelis pieejamajās Rīgas teritorijās.
                  Ģeometrija sagatavota kartes koordinātēs; attēli optimizēti
                  ātrākai ielādei. Detalizācija mainās atbilstoši skatam.
                </p>
                <a
                  href="https://georiga.eu/atvertie-dati/lidar-punktu-makonis/"
                  target="_blank"
                  rel="noreferrer"
                >
                  GEO RĪGA · Rīgas valstspilsētas pašvaldība
                </a>
                <p>
                  <a
                    href="https://creativecommons.org/licenses/by/4.0/"
                    target="_blank"
                    rel="noreferrer"
                  >
                    CC BY 4.0
                  </a>
                </p>
              </MapInfoItem>
            </>
          )}
          <MapInfoItem
            title={
              photo
                ? "Foto karte · avots un uzņemšanas laiks"
                : "Ielu karte · avots"
            }
            order={10}
          >
            <p>
              {photo
                ? PHOTO_MAP.description
                : "Ielas un vietvārdi · OpenStreetMap"}
            </p>
            <a
              href={
                photo
                  ? PHOTO_MAP.sourceUrl
                  : "https://www.openstreetmap.org/copyright"
              }
              target="_blank"
              rel="noreferrer"
            >
              Datu avots ↗
            </a>
          </MapInfoItem>
          <label>
            <input
              type="checkbox"
              checked={buildings3d}
              onChange={(e) => onBuildings3dChange(e.target.checked)}
            />
            <MapLayerIcon kind="buildings3d" />
            <span>
              {photo && buildingModel === "auto" ? "3D fotomodelis" : "3D ēkas"}
            </span>
          </label>
          {buildings3d && (
            <fieldset className={styles.models}>
              <legend>3D ēku modelis</legend>
              {(
                [
                  [
                    "auto",
                    photo ? "Fotomodelis" : "Vienkāršotas ēkas",
                    photo
                      ? "GEO RĪGA realitātes modelis; citur vienkāršotas ēkas"
                      : "OpenStreetMap kontūras visā kartē",
                  ],
                  ["lod2", "Ēkas 3D (LOD2)", "Jumtu formas · Rīga · GEO RĪGA"],
                  [
                    "lod1",
                    "Ēkas 3D (LOD1)",
                    "Bloki ar augstumiem · Rīga · GEO RĪGA",
                  ],
                ] as [BuildingModel, string, string][]
              ).map(([value, label, hint]) => (
                <label key={value}>
                  <input
                    type="radio"
                    name="building-model"
                    value={value}
                    checked={buildingModel === value}
                    onChange={() => onBuildingModelChange(value)}
                  />
                  <span>
                    {label}
                    <small>{hint}</small>
                  </span>
                </label>
              ))}
            </fieldset>
          )}
          {buildings3d && buildingModel !== "auto" && (
            <>
              <p className="map-reality-status" role="status">
                {MODEL_STATUS[buildingModel][buildingsStatus]}
              </p>
              <MapInfoItem
                title={`Ēkas 3D (${buildingModel.toUpperCase()}) · avots`}
                order={11}
              >
                <p>{MODEL_INFO[buildingModel]}</p>
                <a
                  href={GEORIGA_PAGES[buildingModel]}
                  target="_blank"
                  rel="noreferrer"
                >
                  GEO RĪGA · Rīgas valstspilsētas pašvaldība
                </a>
                <p>
                  <a
                    href="https://creativecommons.org/licenses/by/4.0/"
                    target="_blank"
                    rel="noreferrer"
                  >
                    CC BY 4.0
                  </a>
                </p>
              </MapInfoItem>
            </>
          )}
          <h3>Kadastrs</h3>
          <label>
            <input
              type="checkbox"
              checked={parcels}
              onChange={(e) => onParcelsChange(e.target.checked)}
            />{" "}
            <MapLayerIcon kind="parcels" />
            <span>Zemes vienības</span>
          </label>
          <label>
            <input
              type="checkbox"
              checked={buildings}
              onChange={(e) => onBuildingsChange(e.target.checked)}
            />{" "}
            <MapLayerIcon kind="buildings" />
            <span>Ēkas</span>
          </label>
          <input
            className="map-layer-search"
            type="search"
            aria-label="Meklēt slāni"
            placeholder="Meklē slāni…"
            value={query}
            onChange={(event) => onQueryChange(event.target.value)}
          />
          {(!query || PRICE_SEARCH_TEXT.includes(search)) && priceControl}
          {MAP_LAYER_GROUPS.map((group) => {
            const matching = matches(group, false);
            if (!matching.length) return null;
            return (
              <section className="map-layer-group" key={group}>
                <h3>{group}</h3>
                {matching.map(option)}
              </section>
            );
          })}
          {rigaGroups.length > 0 && (
            <section className="map-layer-area" aria-labelledby="map-riga">
              <div className="map-layer-area-head">
                <h3 id="map-riga">
                  <MapPin size={15} aria-hidden="true" />
                  Rīga
                </h3>
                <p className="map-caption">
                  Dati tikai Rīgā un tās tuvākajā apkārtnē
                </p>
              </div>
              {rigaGroups.map(([group, kinds]) => (
                <section className="map-layer-group" key={group}>
                  <h4>{group}</h4>
                  {kinds.map(option)}
                </section>
              ))}
            </section>
          )}
          <MapInfoItem
            title="Kartes dati · pārklājums un precizitāte"
            order={80}
          >
            <p>
              Slāņa tukša vieta nav apliecinājums, ka nav risku vai
              ierobežojumu. Mērījumi ir aptuveni. Kartes kontūras neaizstāj
              zemes robežu plānu.
            </p>
            <button className="map-source-link" onClick={onShowSources}>
              Visi kartes datu avoti ↗
            </button>
          </MapInfoItem>
          <MapInfoFooter />
        </MapHoverSurface>
      </div>
    </MapInfoProvider>
  );
}
