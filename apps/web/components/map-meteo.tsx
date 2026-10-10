import {
  TEMPERATURE_STOPS,
  localTime,
  type MeteoMetadata,
} from "@/lib/map-meteo";
import { number, plural } from "@/lib/format";
import { formatDate } from "@/lib/map-format";
import styles from "./map-item-detail.module.css";

const gradient = `linear-gradient(90deg, ${TEMPERATURE_STOPS.map(
  ([value, color]) =>
    `${color} ${(((value - TEMPERATURE_STOPS[0][0]) / (TEMPERATURE_STOPS[TEMPERATURE_STOPS.length - 1][0] - TEMPERATURE_STOPS[0][0])) * 100).toFixed(1)}%`,
).join(", ")})`;

export function MapMeteoLegend({ metadata }: { metadata?: MeteoMetadata }) {
  return (
    <div className={styles.legend}>
      <div
        className={styles.ramp}
        style={{ background: gradient }}
        role="img"
        aria-label="Temperatūras krāsu skala no −20 līdz 28 grādiem"
      />
      <div className={styles.rampLabels} aria-hidden="true">
        {[-20, 0, 10, 20, 28].map((value) => (
          <span key={value}>{value}°</span>
        ))}
      </div>
      <small>
        Skaitlis aplī — gaisa temperatūra, °C. Pelēks aplis — stacija bez
        temperatūras. <i className={styles.air}>GK</i> — gaisa kvalitātes
        stacija.
      </small>
      {metadata && (
        <small>
          {number(metadata.meteoStations)}{" "}
          {plural(metadata.meteoStations ?? 0, "stacija", "stacijas")}
          {metadata.source.observedAt &&
            ` · novērojumi līdz ${localTime(metadata.source.observedAt)}`}
        </small>
      )}
    </div>
  );
}

export function MapMeteoSource({ metadata }: { metadata?: MeteoMetadata }) {
  if (!metadata) return null;
  const source = metadata.source;
  return (
    <>
      <p>
        Novērojumi: LVĢMC, licence {source.licence}. Dati iegūti{" "}
        {formatDate(source.fetchedAt, "")}
        {source.observedAt &&
          `; jaunākā stunda ${localTime(source.observedAt)} (Latvijas laiks)`}
        . Operatīvajiem datiem veikta tikai pamata kontrole; tie var atšķirties
        no vēlāk pārbaudītajiem.
      </p>
      {metadata.airStations ? (
        <p>
          Gaisa kvalitāte: {metadata.airStations} stacijas{" "}
          <a href={source.airUrl} target="_blank" rel="noreferrer">
            LVĢMC mēneša publikācijā ↗
          </a>
          ; jaunākais mērījums
          {source.airObservedAt
            ? ` ${localTime(source.airObservedAt)} (laiks kā avotā)`
            : ""}
          . Negatīvi (nederīgi) mērījumi nav rādīti. Dati nav reāllaika un nav
          veselības ieteikums.
        </p>
      ) : null}
      <p>
        {number(metadata.count)} punkti. Nav tiešraides; atjauno pēc
        pieprasījuma ne biežāk kā reizi stundā.
      </p>
    </>
  );
}
