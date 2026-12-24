import {
  MOBILITY_LAYERS,
  isMobilityLayer,
  type MobilityMetadata,
} from "@shared/lib/map-mobility";
import { formatDate } from "@shared/lib/map-format";

export default function MapMobilityInfo({
  kind,
  metadata,
}: {
  kind: string;
  metadata?: MobilityMetadata;
}) {
  if (!metadata) return null;
  const source = metadata.source;
  return (
    <>
      {source.publishedAt && (
        <p>
          Avota publikācija: {formatDate(source.publishedAt, "")}
          {source.resourceName && ` · ${source.resourceName}`}
        </p>
      )}
      {source.updatedAt && (
        <p>Avota datu kopija: {formatDate(source.updatedAt, "")}</p>
      )}
      <p>Licence: {source.licence}</p>
      {isMobilityLayer(kind) && (
        <a
          href={MOBILITY_LAYERS[kind].sourceUrl}
          target="_blank"
          rel="noreferrer"
        >
          Datu avots ↗
        </a>
      )}
      <a
        href={`/api/v1/map/mobility/${kind}.geojson`}
        download={`${kind}.geojson`}
      >
        Lejupielādēt slāņa datus · GeoJSON ↗
      </a>
    </>
  );
}
