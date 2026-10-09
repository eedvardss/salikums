"use client";
import { Fragment, useEffect, useState } from "react";
import {
  fetchRigaPropertyFacts,
  type RigaPropertyFacts,
} from "@/lib/map-georiga";
import { formatDate } from "@/lib/map-format";
import { MapInfoItem } from "./map-info";
import styles from "./map-georiga.module.css";

type State = { designation: string; data?: RigaPropertyFacts };

/**
 * GEO RĪGA municipal land, buildings, contracts and heating records whose
 * published cadastral designation equals this object exactly. Hidden when the
 * snapshot is not imported, unreachable or has no exact match.
 */
export default function MapRigaPropertyFacts({
  designation,
}: {
  designation: string;
}) {
  const [state, setState] = useState<State>({ designation: "" });
  const valid = /^(\d{11}|\d{14})$/.test(designation);
  useEffect(() => {
    if (!valid) return;
    const controller = new AbortController();
    setState({ designation });
    fetchRigaPropertyFacts(
      designation,
      AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)]),
    )
      .then((data) => {
        if (!controller.signal.aborted) setState({ designation, data });
      })
      .catch(() => {});
    return () => controller.abort();
  }, [designation, valid]);
  const data = state.designation === designation ? state.data : undefined;
  if (!valid || !data?.groups.length) return null;
  return (
    <>
      {data.groups.map((group) => (
        <details
          key={group.kind}
          className={`map-object-section ${styles.facts}`}
        >
          <summary>
            {group.label}
            <small>
              · {group.items.length}
              {group.limited ? "+" : ""}{" "}
              {group.items.length === 1 ? "ieraksts" : "ieraksti"}
            </small>
          </summary>
          {group.items.map((item) => (
            <div key={item.id} className={styles.record}>
              {group.items.length > 1 && <h4>{item.title}</h4>}
              <dl>
                {item.facts.map((fact) => (
                  <Fragment key={fact.label}>
                    <dt>{fact.label}</dt>
                    <dd>{fact.value}</dd>
                  </Fragment>
                ))}
              </dl>
            </div>
          ))}
          {group.limited && (
            <p className="map-caption">
              Parādīta daļa ierakstu. Pilnu sarakstu skati kartes slānī.
            </p>
          )}
          <p className="map-caption">
            Sasaiste pēc precīza kadastra apzīmējuma {designation}.{" "}
            {group.source.publishedAt &&
              `Avots atjaunots ${formatDate(group.source.publishedAt, "")}`}
          </p>
          <MapInfoItem title={`${group.label} · avots`} order={85}>
            <p>
              {group.source.title} · © GEO RĪGA · CC BY 4.0
              {group.source.fetchedAt && (
                <>
                  <br />
                  Datu kopija: {formatDate(group.source.fetchedAt, "")}
                </>
              )}
            </p>
            {group.source.url && (
              <a href={group.source.url} target="_blank" rel="noreferrer">
                GEO RĪGA datu kopa ↗
              </a>
            )}
          </MapInfoItem>
        </details>
      ))}
    </>
  );
}
