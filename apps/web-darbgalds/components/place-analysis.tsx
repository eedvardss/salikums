"use client";
import { useEffect, useMemo, useState } from "react";
import { CircleAlert, Info, RefreshCw } from "lucide-react";
import {
  analysePlace,
  CHECKS,
  type PlaceAnalysis,
  type PlacePoint,
} from "@shared/lib/place-analysis";
import { arrangeChecks, propertyKeyFacts } from "@shared/lib/place-summary";
import { MapInfoItem } from "@shared/components/map-info";
import PlaceCheck from "@shared/components/place-analysis-check";

/** The point's register checks, filling in as answers arrive. */
function usePlaceAnalysis(point: PlacePoint) {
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

function CheckProgress({ done }: { done: number }) {
  const percent = Math.max(4, Math.round((done / CHECKS.length) * 100));
  return (
    <div className="place-progress" role="status">
      <i style={{ width: `${percent}%` }} />
      <span>Pārbauda reģistrus…</span>
    </div>
  );
}

function PlaceSources({
  analysis,
  onRetry,
}: {
  analysis: PlaceAnalysis;
  onRetry: () => void;
}) {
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
        <button type="button" onClick={onRetry}>
          <RefreshCw size={14} aria-hidden="true" /> Pārbaudīt vēlreiz
        </button>
      )}
    </MapInfoItem>
  );
}

/**
 * Everything the public registers say about one point, in the order a person
 * needs it: what stands out, then what was checked and what could not be.
 */
export default function PlaceAnalysisPanel({ point }: { point: PlacePoint }) {
  const { analysis, retry } = usePlaceAnalysis(point);
  const { signals, groups } = useMemo(
    () => arrangeChecks(analysis),
    [analysis],
  );
  const busy = !analysis?.finished;
  const facts = propertyKeyFacts(analysis);

  return (
    <section className="place" aria-label="Vietas analīze" aria-busy={busy}>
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

      {busy && <CheckProgress done={analysis?.checks.length ?? 0} />}

      <div>
        {analysis && signals.length > 0 && (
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
      </div>
      {analysis?.finished && (
        <PlaceSources analysis={analysis} onRetry={retry} />
      )}
    </section>
  );
}
