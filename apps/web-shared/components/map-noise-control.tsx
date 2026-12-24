"use client";
import {
  NOISE_PERIODS,
  RIGA_NOISE_SOURCES,
  RIGA_NOISE_COVERAGE_NOTE,
  rigaNoiseLayer,
  rigaNoiseSelection,
  selectRigaNoise,
} from "../lib/map-noise";
import { MAP_ENVIRONMENT } from "../lib/map-environment";
import MapLayerLabel from "@design/map-layer-label";
import { NoisePeriodSwitch } from "@design/map-switches";
import Select from "./select";
import { MapInfoItem } from "./map-info";

export default function MapNoiseControl({
  layers,
  onChange,
}: {
  layers: Partial<Record<string, boolean>>;
  onChange: (layers: Partial<Record<string, boolean>>) => void;
}) {
  const selected = rigaNoiseSelection(layers);
  const layer =
    MAP_ENVIRONMENT[rigaNoiseLayer(selected.source, selected.period)];
  return (
    <div className="map-layer-option">
      <label>
        <input
          type="checkbox"
          checked={selected.enabled}
          onChange={(event) =>
            onChange(
              selectRigaNoise(
                layers,
                selected.source,
                selected.period,
                event.target.checked,
              ),
            )
          }
        />
        <MapLayerLabel kind="noiseRiga">Troksnis Rīgā</MapLayerLabel>
      </label>
      {selected.enabled && (
        <div className="map-noise-options">
          <NoisePeriodSwitch
            label="Trokšņa rādītājs"
            value={selected.period}
            options={NOISE_PERIODS.map(({ id, label }) => ({
              value: id,
              label,
            }))}
            onChange={(period) =>
              onChange(selectRigaNoise(layers, selected.source, period))
            }
          />
          <Select
            label="Trokšņa avots"
            showLabel
            value={selected.source}
            options={RIGA_NOISE_SOURCES.map((source) => ({
              value: source.id,
              label: source.label,
            }))}
            onValueChange={(value) => {
              const source = RIGA_NOISE_SOURCES.find(
                (source) => source.id === value,
              );
              if (source)
                onChange(selectRigaNoise(layers, source.id, selected.period));
            }}
          />
          <p className="map-caption">
            2021. gada modelis · {selected.period === "day" ? "Lden" : "Lnight"}
            , dB
          </p>
          <MapInfoItem
            title={`${layer.label} · apzīmējumi un avots`}
            order={20}
          >
            <p>{RIGA_NOISE_COVERAGE_NOTE}</p>
            {layer.legendUrl && (
              <div className="map-layer-legend">
                <img
                  src={layer.legendUrl}
                  alt={`${layer.label}: trokšņa līmeņi`}
                  loading="lazy"
                />
              </div>
            )}
            <a href={layer.sourceUrl} target="_blank" rel="noreferrer">
              Datu avots ↗
            </a>
          </MapInfoItem>
        </div>
      )}
    </div>
  );
}
