"use client";
import { useEffect, useState } from "react";
import type { ItemDetail } from "@shared/lib/map-overlays";
import { number } from "@shared/lib/format";
import { formatDate } from "@shared/lib/map-format";
import styles from "@design/map-item-detail.module.css";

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
  return <MapDepartures feed={detail.feed} stopId={detail.stopId} />;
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
