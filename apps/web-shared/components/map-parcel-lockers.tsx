import { formatDate } from "@shared/lib/map-format";
import {
  PARCEL_CARRIERS,
  parcelLegend,
  parcelSummary,
  type ParcelCarrier,
  type ParcelMetadata,
} from "@shared/lib/map-parcel-lockers";

const format = new Intl.NumberFormat("lv-LV");

function CarrierDot({
  carrier,
  ring = false,
}: {
  carrier: ParcelCarrier;
  ring?: boolean;
}) {
  const { color, ink, letter } = PARCEL_CARRIERS[carrier];
  return (
    <i
      className={ring ? "map-parcel-dot ring" : "map-parcel-dot"}
      style={
        ring
          ? { borderColor: color }
          : { background: color, color: ink, borderColor: "#fff" }
      }
      aria-hidden="true"
    >
      {ring ? "" : letter}
    </i>
  );
}

/** Carrier colours plus letters, and the locker/pickup/group marker shapes. */
export function MapParcelLegend({ metadata }: { metadata?: ParcelMetadata }) {
  return (
    <div className="map-parcel-legend">
      <ul aria-label="Pārvadātāji">
        {parcelLegend(metadata).map((item) => (
          <li key={item.key}>
            <CarrierDot carrier={item.key} />
            <span>{item.label}</span>
            {metadata && (
              <small>
                {item.count !== undefined
                  ? format.format(item.count)
                  : "nav datu"}
                {item.status === "stale" && " · iepriekšējā kopija"}
              </small>
            )}
          </li>
        ))}
      </ul>
      <ul aria-label="Apzīmējumi" className="map-parcel-shapes">
        <li>
          <i className="map-parcel-dot shape" aria-hidden="true" />
          Pakomāts
        </li>
        <li>
          <i className="map-parcel-dot shape ring" aria-hidden="true" />
          Saņemšanas punkts ar personālu
        </li>
        <li>
          <i className="map-parcel-dot group" aria-hidden="true">
            12
          </i>
          Vairākas vietas — pietuvini
        </li>
      </ul>
      {metadata && <small>{parcelSummary(metadata)}</small>}
    </div>
  );
}

/** Per-carrier provenance: feed, retrieval and source dates, refresh state. */
export function MapParcelSource({ metadata }: { metadata?: ParcelMetadata }) {
  if (!metadata) return null;
  return (
    <>
      {Object.entries(metadata.carriers).map(([key, info]) => {
        if (!info) return null;
        const updated = info.source.updatedAt ?? info.source.lastModified;
        return (
          <p key={key}>
            <strong>{info.label}</strong>: vietu skaits{" "}
            {format.format(info.count)} · saņemts{" "}
            {formatDate(info.source.fetchedAt, "")}
            {updated && ` · avota izmaiņas ${formatDate(updated, "")}`}
            {info.status === "stale" &&
              ` · pēdējā atjaunošana ${formatDate(info.lastAttemptAt, "")} neizdevās, rādīta iepriekšējā kopija`}{" "}
            <a href={info.source.url} target="_blank" rel="noreferrer">
              plūsma ↗
            </a>
          </p>
        );
      })}
      {Object.entries(metadata.unavailable ?? {}).map(([key, info]) =>
        info ? (
          <p key={key}>
            <strong>{info.label}</strong>: dati vēl nav importēti.
          </p>
        ) : null,
      )}
      <p>
        Pārvadātāji šīm plūsmām nav publicējuši licenci vai atkalizmantošanas
        noteikumus; vietas rādām ar atsauci uz katru pārvadātāju un bez
        lejupielādes.
      </p>
      {metadata.excluded && (
        <details className="map-parcel-excluded">
          <summary>Kāpēc nav DPD, Unisend, uDrop un pasta nodaļu</summary>
          <ul>
            {Object.entries(metadata.excluded).map(([key, reason]) => (
              <li key={key}>{reason}</li>
            ))}
          </ul>
        </details>
      )}
      <p>Slānis sagatavots {formatDate(metadata.builtAt, "")}</p>
    </>
  );
}
