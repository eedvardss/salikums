"use client";
import { Fragment, useEffect, useState } from "react";
import {
  CROP_CODES,
  MELIORATION_LEGEND,
  RELIEF_LATVIA,
  type RuralKind,
} from "@shared/lib/map-rural";
import { formatDate } from "@shared/lib/map-format";
import styles from "@design/map-item-detail.module.css";

type ReliefMetadata = {
  builtAt: string;
  source: { title: string; licence: string; heightSystem: string };
};

/** `undefined` while loading, `null` when this server has not prepared the relief. */
function useReliefMetadata(active: boolean) {
  const [metadata, setMetadata] = useState<ReliefMetadata | null>();
  useEffect(() => {
    if (!active) return;
    const abort = new AbortController();
    fetch("/api/v1/map/relief/metadata", { signal: abort.signal })
      .then(async (response) =>
        setMetadata(
          response.ok ? ((await response.json()) as ReliefMetadata) : null,
        ),
      )
      .catch(() => {
        if (!abort.signal.aborted) setMetadata(null);
      });
    return () => abort.abort();
  }, [active]);
  return metadata;
}

export function MapRuralLegend({ kind }: { kind: RuralKind }) {
  const relief = useReliefMetadata(kind === RELIEF_LATVIA);
  if (kind === "melioration")
    return (
      <div className={styles.legend}>
        <div className={styles.swatches}>
          {MELIORATION_LEGEND.map((item) => (
            <span key={item.label}>
              <i
                className={item.area ? styles.area : undefined}
                style={{
                  borderColor: item.color,
                  background: item.area ? `${item.color}2e` : undefined,
                }}
                aria-hidden="true"
              />
              {item.label}
            </span>
          ))}
        </div>
        <small>Grāvji un caurules redzami tuvinot.</small>
      </div>
    );
  if (kind === RELIEF_LATVIA)
    return (
      <div className={styles.legend}>
        <div
          className={styles.shade}
          role="img"
          aria-label="Ēnojums no tumša (ēnā) līdz gaiša (apgaismota nogāze)"
        />
        <div className={styles.rampLabels} aria-hidden="true">
          <span>ēnā</span>
          <span>apgaismota nogāze</span>
        </div>
        {relief === null && (
          <small role="status">
            Reljefa modelis šajā serverī vēl nav sagatavots.
          </small>
        )}
      </div>
    );
  return (
    <div className={styles.legend}>
      <small>
        {kind === "fieldBlocks"
          ? "Zaļa kontūra — LAD lauku bloka robeža."
          : "Zaļa kontūra — deklarētā lauka robeža; kultūra redzama klikšķī."}{" "}
        Parādās no 14. tuvinājuma.
      </small>
      {kind === "declaredFields" && (
        <details>
          <summary>Kultūru kodi uz kartes</summary>
          <dl className={styles.codes}>
            {CROP_CODES.map(([code, name]) => (
              <Fragment key={code}>
                <dt>{code}</dt>
                <dd>{name}</dd>
              </Fragment>
            ))}
          </dl>
          <small>Biežākie kodi; pārējos rāda klikšķis uz lauka.</small>
        </details>
      )}
    </div>
  );
}

const SERVICES: Record<RuralKind, string> = {
  melioration:
    "Meliorācijas kadastra karte (VRAA INSPIRE WMS, ĢEOLatvija), licence CC0. Tiek attēlota no mūsu servera; saglabātās flīzes atjauno ne retāk kā reizi 30 dienās.",
  fieldBlocks:
    "LAD lauku bloku ģeotelpiskā informācija (ĢEOLatvija WMS, ikdienas atjauninājums), licence CC0. Mūsu kopija atjaunojas ne retāk kā reizi 30 dienās.",
  declaredFields:
    "LAD klientu deklarētie lauki (ĢEOLatvija “Lauku informācija” WMS), licence CC0. Dati nesatur klientu vārdus vai numurus. Mūsu kopija atjaunojas ne retāk kā reizi 30 dienās.",
  reliefLatvia:
    "LĢIA digitālais reljefa modelis ar 20 m soli, atvērto datu licence CC BY 4.0. Ēnojums aprēķināts mūsu serverī, modelis nav mainīts.",
};

export function MapRuralSource({ kind }: { kind: RuralKind }) {
  const relief = useReliefMetadata(kind === RELIEF_LATVIA);
  return (
    <>
      <p>{SERVICES[kind]}</p>
      {relief && (
        <p>
          Sagatavots {formatDate(relief.builtAt, "")} · augstumi{" "}
          {relief.source.heightSystem}.
        </p>
      )}
    </>
  );
}
