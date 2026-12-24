import {
  COMMUNITY_LAYERS,
  ENERGY_COLORS,
  POPULATION_COLORS,
  type CommunityKind,
  type CommunityMetadata,
} from "@shared/lib/map-community";
import { formatDate } from "@shared/lib/map-format";

const format = new Intl.NumberFormat("lv-LV");

export default function MapCommunityLegend({
  kind,
  metadata,
  onLocate,
}: {
  kind: CommunityKind;
  metadata?: CommunityMetadata;
  onLocate: () => void;
}) {
  return (
    <div className="map-community-legend">
      {kind === "buildingEnergy" && (
        <div
          className="map-energy-scale"
          aria-label="Energoefektivitātes klases"
        >
          {Object.entries(ENERGY_COLORS).map(([key, color]) => (
            <span key={key} style={{ background: color }}>
              {key}
            </span>
          ))}
        </div>
      )}
      {kind === "populationDensity" && (
        <>
          <div
            className="map-population-scale"
            aria-label="Iedzīvotāji uz kvadrātkilometru"
          >
            {POPULATION_COLORS.map((color, index) => (
              <span key={color}>
                <i style={{ background: color }} />
                {["1–10", "11–100", "101–1000", "1001–5000", ">5000"][index]}
              </span>
            ))}
          </div>
          <small>
            {metadata?.year ?? ""} · iedzīvotāji/km² · eksperimentālā statistika
          </small>
        </>
      )}
      {kind === "cycling" && (
        <div className="map-community-lines">
          <span>
            <i />
            Esošs
          </span>
          <span>
            <i className="planned" />
            Plānots
          </span>
          <span>
            <i className="unknown" />
            Nav zināms
          </span>
        </div>
      )}
      {metadata && (
        <small>
          {metadata.routes !== undefined
            ? `${format.format(metadata.routeGeometries ?? metadata.routes)} līnijas · ${format.format(metadata.stops ?? 0)} ${kind === "trains" ? "stacijas" : "pieturas"}`
            : kind === "shelters"
              ? `${metadata.entrances} ieejas · ${metadata.buildings} ēkas`
              : `${format.format(metadata.count)} ${kind === "populationDensity" ? "šūnas" : "objekti"}`}
        </small>
      )}
      {(kind === "cycling" || kind === "shelters") && (
        <button className="map-source-link" onClick={onLocate}>
          Rādīt Rīgā ↗
        </button>
      )}
    </div>
  );
}
export function MapCommunitySource({
  kind,
  metadata,
}: {
  kind: CommunityKind;
  metadata?: CommunityMetadata;
}) {
  const source = metadata?.source;
  return (
    <>
      {source && (
        <p>
          {source.publisher} · {source.licence}
          <br />
          Avota aktualizācija:{" "}
          {formatDate(source.updatedAt || source.publishedAt, "")}
          <br />
          Datu kopija: {formatDate(source.fetchedAt, "")}
        </p>
      )}
      {metadata?.geometrySource && (
        <p>
          Ēku kontūras: {metadata.geometrySource.publisher} ·{" "}
          {metadata.geometrySource.licence}
        </p>
      )}
      {kind === "populationDensity" && (
        <p>
          Eksperimentālā statistika · {metadata?.year}-01-01. Šūnām ar nelielu
          iedzīvotāju skaitu saglabāts avota konfidencialitātes intervāls 1–10.
        </p>
      )}
      {source?.mirror && (
        <p>
          Avota arhīvs:{" "}
          <a href={source.mirrorUrl} target="_blank" rel="noreferrer">
            {source.mirror}
          </a>{" "}
          · {formatDate(source.archiveDownloadedAt, "")}
        </p>
      )}
      {metadata?.serviceFrom && (
        <p>
          Saraksta aptvertais periods: {formatDate(metadata.serviceFrom, "")}–
          {formatDate(metadata.serviceUntil, "")} Ne visi maršruti kursē katru
          dienu.
        </p>
      )}
      {metadata?.routes !== undefined &&
        metadata.routeGeometries !== undefined &&
        metadata.routes !== metadata.routeGeometries && (
          <p>
            {metadata.routes} maršruti avotā; {metadata.routeGeometries} ir
            publicēta līnijas ģeometrija. Pārējiem līnijas nav izdomātas.
          </p>
        )}
      <a
        href={source?.url ?? COMMUNITY_LAYERS[kind].sourceUrl}
        target="_blank"
        rel="noreferrer"
      >
        Datu avots ↗
      </a>
    </>
  );
}
