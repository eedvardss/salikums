"use client";
import { useEffect, useState } from "react";
import type { ItemDetail } from "@/lib/map-overlays";
import { isStale, localTime, stampMs, type MeteoSeries } from "@/lib/map-meteo";
import { number } from "@/lib/format";
import { formatDate } from "@/lib/map-format";
import styles from "./map-item-detail.module.css";

type Load<T> = { data?: T; status: "loading" | "ready" | "missing" | "error" };

/** One request per popup item; a 503 means the local data is not prepared yet. */
function useLocalJson<T>(url: string): Load<T> {
  const [state, setState] = useState<Load<T> & { url?: string }>({
    status: "loading",
  });
  useEffect(() => {
    const abort = new AbortController();
    fetch(url, { signal: abort.signal })
      .then(async (response) => {
        if (response.status === 503 || response.status === 404)
          return setState({ url, status: "missing" });
        if (!response.ok) throw new Error(String(response.status));
        setState({ url, status: "ready", data: (await response.json()) as T });
      })
      .catch(() => {
        if (!abort.signal.aborted) setState({ url, status: "error" });
      });
    return () => abort.abort();
  }, [url]);
  return state.url === url ? state : { status: "loading" };
}

export default function MapItemDetail({ detail }: { detail: ItemDetail }) {
  return detail.type === "departures" ? (
    <MapDepartures feed={detail.feed} stopId={detail.stopId} />
  ) : (
    <MapMeteoSeries stationId={detail.stationId} />
  );
}

type Departure = {
  route: string;
  mode?: string;
  headsign: string;
  time: string;
  day: string;
  minutes: number;
};
type Departures = {
  departures: Departure[];
  moreSoon: number;
  upcoming: Departure[];
  serviceUntil?: string;
  expired: boolean;
  source: { publisher: string; licence: string };
};

function DepartureRow({ item }: { item: Departure }) {
  const route = item.mode ? `${item.mode} ${item.route}` : item.route;
  return (
    <li>
      <b>{item.time}</b>
      <span className={styles.route}>{route}</span>
      <span className={styles.headsign}>{item.headsign}</span>
      <small>
        {item.day || (item.minutes < 60 ? `pēc ${item.minutes} min` : "")}
      </small>
    </li>
  );
}

function MapDepartures({ feed, stopId }: { feed: string; stopId: string }) {
  const result = useLocalJson<Departures>(
    `/api/v1/map/departures/${feed}/${encodeURIComponent(stopId)}`,
  );
  // Not prepared on this server: the stop popup simply has no departures block.
  if (result.status === "missing") return null;
  const data = result.data;
  return (
    <section className={styles.block} aria-label="Nākamie reisi">
      <h4>Nākamie reisi</h4>
      {result.status === "loading" && <p role="status">Ielādē reisus…</p>}
      {result.status === "error" && (
        <p role="alert">Reisu laikus neizdevās ielādēt.</p>
      )}
      {data && data.departures.length > 0 && (
        <ul className={styles.departures}>
          {data.departures.map((item, index) => (
            <DepartureRow key={index} item={item} />
          ))}
        </ul>
      )}
      {data && data.moreSoon > 0 && (
        <p className={styles.note}>
          Vēl {data.moreSoon} reisi tuvākajās 6 stundās.
        </p>
      )}
      {data && !data.departures.length && !data.expired && (
        <>
          <p className={styles.note}>Tuvākajās 6 stundās reisu nav.</p>
          {data.upcoming.length > 0 && (
            <ul className={styles.departures}>
              {data.upcoming.map((item, index) => (
                <DepartureRow key={index} item={item} />
              ))}
            </ul>
          )}
        </>
      )}
      {data?.expired && (
        <p className={styles.note}>
          Iekļautais saraksts beidzas {formatDate(toIso(data.serviceUntil), "")}
          . Šo laiku reisu dati nav ielādēti.
        </p>
      )}
      {data && (
        <p className={styles.note}>
          Pēc publicētā saraksta (Latvijas laiks) · {data.source.publisher} ·{" "}
          {data.source.licence}. Nav tiešraides: kavējumi un atcelti reisi nav
          zināmi.
        </p>
      )}
    </section>
  );
}

const toIso = (compact?: string) =>
  compact
    ? `${compact.slice(0, 4)}-${compact.slice(4, 6)}-${compact.slice(6, 8)}`
    : "";

const SERIES: Record<string, { bars?: boolean; digits: number }> = {
  temperature: { digits: 1 },
  precipitation: { bars: true, digits: 1 },
  wind: { digits: 1 },
  pm25: { digits: 0 },
  pm10: { digits: 0 },
  no2: { digits: 0 },
  o3: { digits: 0 },
};

function MapMeteoSeries({ stationId }: { stationId: string }) {
  const result = useLocalJson<MeteoSeries>(
    `/api/v1/map/meteo/stations/${encodeURIComponent(stationId)}`,
  );
  if (result.status === "missing") return null;
  const data = result.data;
  const keys = data
    ? Object.keys(SERIES).filter((key) => (data.series[key] ?? []).length > 1)
    : [];
  return (
    <section className={styles.block} aria-label="Pēdējo 24 stundu gaita">
      <h4>
        {data?.stationType === "air"
          ? "Pēdējās publicētās stundas"
          : "Pēdējās 24 stundas"}
      </h4>
      {result.status === "loading" && <p role="status">Ielādē datus…</p>}
      {result.status === "error" && (
        <p role="alert">Staciju datus neizdevās ielādēt.</p>
      )}
      {data && isStale(data.observedAt) && data.stationType === "meteo" && (
        <p className={styles.note}>
          Jaunāko novērojumu nav: pēdējie dati ir no{" "}
          {localTime(data.observedAt)}.
        </p>
      )}
      {data &&
        keys.map((key) => {
          const meta = data.parameters[key] ?? data.air[key];
          return (
            <Sparkline
              key={key}
              label={meta.label}
              unit={meta.unit}
              points={data.series[key]}
              {...SERIES[key]}
            />
          );
        })}
      {data && !keys.length && (
        <p className={styles.note}>Šai stacijai nav stundu gaitas datu.</p>
      )}
    </section>
  );
}

const WIDTH = 120;
const HEIGHT = 30;

/** Compact chart of one series: line, or bars for hourly sums. */
export function Sparkline({
  label,
  unit,
  points,
  bars = false,
  digits = 1,
}: {
  label: string;
  unit: string;
  points: [string, number][];
  bars?: boolean;
  digits?: number;
}) {
  const values = points.map(([, value]) => value);
  const min = bars ? 0 : Math.min(...values);
  const max = Math.max(...values, bars ? 0.1 : -Infinity);
  const span = max - min || 1;
  const first = stampMs(points[0][0]);
  const last = stampMs(points[points.length - 1][0]);
  const x = (stamp: string) =>
    last === first
      ? WIDTH
      : ((stampMs(stamp) - first) / (last - first)) * WIDTH;
  const y = (value: number) =>
    HEIGHT - 2 - ((value - min) / span) * (HEIGHT - 4);
  const step = Math.max(2, WIDTH / points.length - 1);
  const fmt = (value: number) => number(value, digits);
  const summary = `${label}: ${fmt(values[values.length - 1])} ${unit}, pēdējās ${points.length} vērtības no ${fmt(Math.min(...values))} līdz ${fmt(Math.max(...values))}`;
  return (
    <figure className={styles.spark}>
      <figcaption>
        <span>{label}</span>
        <b>
          {fmt(values[values.length - 1])} {unit}
        </b>
      </figcaption>
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        preserveAspectRatio="none"
        role="img"
        aria-label={summary}
      >
        {bars ? (
          points.map(([stamp, value]) => (
            <rect
              key={stamp}
              x={x(stamp) - step / 2}
              y={y(value)}
              width={step}
              height={Math.max(0, HEIGHT - 2 - y(value))}
              rx={0.6}
            />
          ))
        ) : (
          <polyline
            points={points
              .map(([stamp, value]) => `${x(stamp)},${y(value)}`)
              .join(" ")}
            fill="none"
            vectorEffect="non-scaling-stroke"
          />
        )}
      </svg>
      <small>
        {fmt(Math.min(...values))} – {fmt(Math.max(...values))} {unit}
      </small>
    </figure>
  );
}
