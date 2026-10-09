"use client";
import { useEffect, useState } from "react";
import { ChevronRight } from "lucide-react";
import { MapInfoItem } from "./map-info";
import { formatDate } from "@/lib/map-format";
import {
  parsePropertyRisks,
  riskSummary,
  stateText,
  type PropertyRisks,
  type RiskRow,
  type RiskState,
} from "@/lib/map-property-risks";
import styles from "./map-property-risks.module.css";

const when = (date: string | null) =>
  date ? (/^\d{4}-\d{2}-\d{2}/.test(date) ? formatDate(date) : date) : "";

function Badge({ state }: { state: RiskState }) {
  const text = stateText(state);
  return text ? (
    <span className={styles.badge} data-state={state}>
      {text}
    </span>
  ) : null;
}

function Row({ row }: { row: RiskRow }) {
  return (
    <details
      className={styles.row}
      data-state={row.state}
      open={row.state === "signal" || row.state === "info"}
    >
      <summary>
        <ChevronRight size={14} aria-hidden="true" className={styles.chevron} />
        <strong>{row.label}</strong>
        <Badge state={row.state} />
      </summary>
      <dl className={styles.parts}>
        {row.parts.map((part) => (
          <div key={part.label} data-state={part.state}>
            <dt>{part.label}</dt>
            <dd>
              {part.value && part.state !== "nodata" ? (
                <>
                  {part.value}
                  {part.date && <small> · {when(part.date)}</small>}
                </>
              ) : (
                <span className={styles.quiet}>{stateText(part.state)}</span>
              )}
            </dd>
          </div>
        ))}
      </dl>
    </details>
  );
}

/**
 * Fixed-threshold signals around one parcel or building from the integrated
 * local layers. States are explicit: signal, covered and nothing found, or no data.
 */
export default function MapPropertyRisks({
  point,
  kind,
  reference,
}: {
  point: { lng: number; lat: number };
  kind: "parcel" | "building";
  reference: string;
}) {
  const key = `${kind}/${reference}`;
  const [state, setState] = useState<{
    key: string;
    data?: PropertyRisks;
    error?: boolean;
  }>({ key: "" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setState({ key });
    const query = new URLSearchParams({
      lng: String(point.lng),
      lat: String(point.lat),
      kind,
      reference,
    });
    fetch(`/api/v1/map/property-risks?${query}`, {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(25_000)]),
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Risks unavailable");
        return parsePropertyRisks(await response.json());
      })
      .then((data) => {
        if (!controller.signal.aborted) setState({ key, data });
      })
      .catch(() => {
        if (!controller.signal.aborted) setState({ key, error: true });
      });
    return () => controller.abort();
    // The reference identifies the request; the point only locates it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, attempt]);
  const current = state.key === key ? state : { key };
  if (current.error)
    return (
      <p className={styles.note}>
        Riski un apkārtne nav pieejami.{" "}
        <button type="button" onClick={() => setAttempt((n) => n + 1)}>
          Mēģināt vēlreiz
        </button>
      </p>
    );
  if (!current.data)
    return (
      <p className={styles.note} role="status">
        Pārbauda riskus un apkārtni…
      </p>
    );
  const { rows, summary } = current.data;
  const sources = rows.flatMap((row) =>
    row.sources.map((source) => ({ row: row.label, source })),
  );
  return (
    <section className={styles.card} aria-label="Riski un apkārtne">
      <header>
        <h2>Riski un apkārtne</h2>
        <span>{riskSummary(summary)}</span>
      </header>
      {rows.map((row) => (
        <Row key={row.id} row={row} />
      ))}
      <p className={styles.note}>
        Signāls ir datu atzīme pēc noteiktiem sliekšņiem, nevis īpašuma vērtības
        vērtējums.
      </p>
      <MapInfoItem title="Riski un apkārtne · avoti un sliekšņi" order={20}>
        {rows
          .filter((row) => row.note)
          .map((row) => (
            <p key={row.id}>
              <b>{row.label}.</b> {row.note}
            </p>
          ))}
        <ul className={styles.sources}>
          {sources.map(({ row, source }) => (
            <li key={`${row}/${source.name}`}>
              {source.url ? (
                <a href={source.url} target="_blank" rel="noreferrer">
                  {source.name} ↗
                </a>
              ) : (
                source.name
              )}
              {source.licence && <> · {source.licence}</>}
              {source.date && <> · dati {when(source.date)}</>}
            </li>
          ))}
        </ul>
      </MapInfoItem>
    </section>
  );
}
