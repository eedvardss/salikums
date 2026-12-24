"use client";
import type { Map as MapLibreMap } from "maplibre-gl";
import {
  GEORIGA_LAYERS,
  GEORIGA_NOISE,
  georigaNoiseSelection,
  selectGeorigaNoise,
  type GeorigaKind,
} from "@shared/lib/map-georiga";
import { formatDate } from "@shared/lib/map-format";
import type { VectorLayer } from "@shared/lib/map-vector-overlays";
import { MapInfoItem } from "@shared/components/map-info";
import MapLayerIcon from "./map-layer-icon";
import Select from "@shared/components/select";
import styles from "./map-georiga.module.css";

const count = new Intl.NumberFormat("lv-LV");
const RIGA: [[number, number], [number, number]] = [
  [23.93, 56.86],
  [24.33, 57.09],
];

/** Swatches from the imported snapshot, its object count and a Riga shortcut. */
export function MapGeorigaLegend({
  kind,
  metadata,
  checked,
  map,
}: {
  kind: GeorigaKind;
  metadata?: VectorLayer;
  checked: boolean;
  map: MapLibreMap | null;
}) {
  if (!metadata)
    return (
      <p className="map-caption" role="status">
        {checked
          ? "Slāņa dati vēl nav importēti šajā serverī."
          : "Ielādē slāņa aprakstu…"}
      </p>
    );
  const legend = metadata.legend ?? [];
  return (
    <div className="map-community-legend">
      {kind === "rigaHeatingEfficiency" ? (
        <div className="map-energy-scale" aria-label="Apkures klases">
          {legend.map(([label, color]) => (
            <span key={label} style={{ background: color }}>
              {label}
            </span>
          ))}
        </div>
      ) : (
        legend.length > 0 && (
          <ul className={styles.legend} aria-label="Apzīmējumi">
            {legend.map(([label, color]) => (
              <li key={label}>
                <i style={{ background: color }} aria-hidden="true" />
                {label}
              </li>
            ))}
          </ul>
        )
      )}
      <small>
        {metadata.featureCount !== undefined &&
          `${count.format(metadata.featureCount)} objekti · `}
        GEO RĪGA
      </small>
      <button
        type="button"
        className="map-source-link"
        onClick={() =>
          map?.fitBounds(RIGA, { padding: 40, duration: 700, maxZoom: 12 })
        }
      >
        Rādīt Rīgā ↗
      </button>
    </div>
  );
}

/** Licence, publication and copy dates of the imported files. */
export function MapGeorigaSource({
  kind,
  metadata,
}: {
  kind: GeorigaKind;
  metadata?: VectorLayer;
}) {
  const layer = GEORIGA_LAYERS[kind];
  const sources = metadata?.sources ?? [];
  const published = sources
    .map((source) => source.publishedAt ?? "")
    .filter(Boolean)
    .toSorted()
    .at(-1);
  const fetched = sources
    .map((source) => source.fetchedAt ?? "")
    .filter(Boolean)
    .toSorted()
    .at(-1);
  return (
    <>
      <p>
        Rīgas valstspilsētas pašvaldība · GEO RĪGA ·{" "}
        <a
          href="https://creativecommons.org/licenses/by/4.0/"
          target="_blank"
          rel="noreferrer"
        >
          CC BY 4.0
        </a>
        {published && (
          <>
            <br />
            Avota datne atjaunota: {formatDate(published, "")}
          </>
        )}
        {fetched && (
          <>
            <br />
            Datu kopija: {formatDate(fetched, "")}
          </>
        )}
      </p>
      <a href={layer.sourceUrl} target="_blank" rel="noreferrer">
        GEO RĪGA datu kopa ↗
      </a>
      {sources[0]?.packageUrl && (
        <a href={sources[0].packageUrl} target="_blank" rel="noreferrer">
          data.gov.lv ieraksts ↗
        </a>
      )}
    </>
  );
}

/** One entry for the additional GEO RĪGA noise maps; one map is shown at a time. */
export function MapGeorigaNoiseControl({
  layers,
  metadata,
  checked,
  zoom,
  map,
  onChange,
}: {
  layers: Partial<Record<string, boolean>>;
  metadata: Record<string, VectorLayer>;
  checked: boolean;
  zoom: number;
  map: MapLibreMap | null;
  onChange: (layers: Partial<Record<string, boolean>>) => void;
}) {
  const selected = georigaNoiseSelection(layers);
  const layer = GEORIGA_LAYERS[selected.kind];
  return (
    <div className="map-layer-option map-noise-control">
      <label>
        <input
          type="checkbox"
          checked={selected.enabled}
          onChange={(event) =>
            onChange(
              selectGeorigaNoise(layers, selected.kind, event.target.checked),
            )
          }
        />
        <MapLayerIcon kind="rigaNoise2021Day" />
        <span className="map-layer-name">Troksnis · citi periodi</span>
      </label>
      {selected.enabled && (
        <div className="map-noise-options">
          <Select
            label="Trokšņa karte"
            showLabel
            value={selected.kind}
            options={GEORIGA_NOISE.map((item) => ({
              value: item.kind,
              label: item.label,
            }))}
            onValueChange={(value) =>
              onChange(selectGeorigaNoise(layers, value))
            }
          />
          {zoom < layer.minzoom && (
            <p className="map-caption">
              Pietuvini karti, lai redzētu šo slāni.
            </p>
          )}
          <MapGeorigaLegend
            kind={selected.kind}
            metadata={metadata[selected.kind]}
            checked={checked}
            map={map}
          />
          <MapInfoItem title={`${layer.label} · avots`} order={20}>
            <p>{layer.description}</p>
            <MapGeorigaSource
              kind={selected.kind}
              metadata={metadata[selected.kind]}
            />
          </MapInfoItem>
        </div>
      )}
    </div>
  );
}
