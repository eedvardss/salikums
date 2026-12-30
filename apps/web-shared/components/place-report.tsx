"use client";
import { useEffect, useMemo, useState } from "react";
import { CircleAlert, Info, RefreshCw } from "lucide-react";
import {
  analysePlace,
  CHECKS,
  type PlaceAnalysis,
  type PlacePoint,
} from "../lib/place-analysis";
import { arrangeChecks, propertyKeyFacts } from "../lib/place-summary";
import { MapInfoItem } from "./map-info";
import PlaceCheck from "./place-analysis-check";

/** The point's register checks, filling in as answers arrive. */
function useChecks(point: PlacePoint) {
  const [analysis, setAnalysis] = useState<PlaceAnalysis | null>(null);
  const [attempt, setAttempt] = useState(0);
  const key = `${point.lng.toFixed(6)},${point.lat.toFixed(6)}`;
  useEffect(() => {
    const abort = new AbortController();
    setAnalysis(null);
    void analysePlace(point, abort.signal, setAnalysis).catch(() => {});
    return () => abort.abort();
    // The point object is recreated by the parent; its coordinates identify it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, attempt]);
  return { analysis, retry: () => setAttempt((previous) => previous + 1) };
}

/** The checks of a point arranged for reading: key facts, signals, then the rest by group. */
export function usePlaceReport(point: PlacePoint) {
  const { analysis, retry } = useChecks(point);
  const { signals, groups } = useMemo(
    () => arrangeChecks(analysis),
    [analysis],
  );
  return {
    analysis,
    retry,
    busy: !analysis?.finished,
    facts: propertyKeyFacts(analysis),
    signals,
    groups,
  };
}

type PlaceReport = ReturnType<typeof usePlaceReport>;

function CheckProgress({ done }: { done: number }) {
  const percent = Math.max(4, Math.round((done / CHECKS.length) * 100));
  return (
    <div className="place-progress" role="status">
      <i style={{ width: `${percent}%` }} />
      <span>Pārbauda reģistrus…</span>
    </div>
  );
}

/** Which sources answered, once every check is done. */
export function PlaceSources({ report }: { report: PlaceReport }) {
  const { analysis } = report;
  if (!analysis?.finished) return null;
  const { coverage } = analysis;
  return (
    <MapInfoItem title="Vietas analīze · avoti un pārklājums" order={20}>
      <p>
        Pārbaudīti {coverage.answered} no {coverage.total} avotiem
        {coverage.outside ? ` · ${coverage.outside} ārpus tvēruma` : ""}
        {coverage.unavailable ? ` · ${coverage.unavailable} nav pieejami` : ""}.
      </p>
      {analysis.checks
        .filter((check) => check.status === "unavailable")
        .map((check) => (
          <p key={check.id}>{check.label}: avots pašlaik nav pieejams.</p>
        ))}
      <p>
        Informatīvs raksturs. Ieraksta neesamība nav apliecinājums, ka nav riska
        vai ierobežojuma; pārbaudi oficiālajā avotā.
      </p>
      {coverage.unavailable > 0 && (
        <button type="button" onClick={report.retry}>
          <RefreshCw size={14} aria-hidden="true" /> Pārbaudīt vēlreiz
        </button>
      )}
    </MapInfoItem>
  );
}

/** The parcel, building and energy class, and how far the checks have come. */
export function PlaceFacts({
  report: { analysis, facts, busy },
}: {
  report: PlaceReport;
}) {
  return (
    <>
      {facts.length > 0 && (
        <dl className="place-keys">
          {facts.map((fact) => (
            <div key={fact.label}>
              <dt>{fact.label}</dt>
              <dd>{fact.value}</dd>
              {fact.hint && <small>{fact.hint}</small>}
            </div>
          ))}
        </dl>
      )}
      {analysis?.cadastreUnavailable && (
        <p className="map-caption" role="status">
          Zemes un ēkas pamatdatus pašlaik nevar ielādēt — VZD kartes serviss
          neatbild.
        </p>
      )}

      {busy && <CheckProgress done={analysis?.checks.length ?? 0} />}
    </>
  );
}

/** What stands out at the point, then everything else that was found. */
export function PlaceFindings({
  report: { signals, groups },
}: {
  report: PlaceReport;
}) {
  return (
    <>
      {signals.length > 0 && (
        <div className="place-signals">
          <h3>Svarīgākais</h3>
          {signals.map(({ signal, check }) => (
            <PlaceCheck
              key={signal.id}
              check={check}
              signal={{
                level: signal.level,
                title: signal.title,
                icon:
                  signal.level === "attention" ? (
                    <CircleAlert size={18} aria-hidden="true" />
                  ) : (
                    <Info size={18} aria-hidden="true" />
                  ),
              }}
            />
          ))}
        </div>
      )}
      {groups.length > 0 && (
        <details className="place-more" open>
          <summary>
            Vēl par apkārtni ·{" "}
            {groups.reduce((sum, group) => sum + group.found.length, 0)}
          </summary>
          {groups.map(({ group, found }) => (
            <div className="place-group" key={group}>
              <h3>{group}</h3>
              {found.map((check) => (
                <PlaceCheck key={check.id} check={check} />
              ))}
            </div>
          ))}
        </details>
      )}
    </>
  );
}
