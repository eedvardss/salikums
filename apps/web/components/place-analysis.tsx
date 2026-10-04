"use client";
import { MapInfoItem } from "./map-info";

import { useEffect, useMemo, useState } from "react";
import {
  ArrowUpRight,
  ChevronRight,
  CircleAlert,
  Info,
  RefreshCw,
} from "lucide-react";
import {
  analysePlace,
  type PlaceAnalysis,
  type PlacePoint,
} from "@/lib/place-analysis";
import {
  GROUP_ORDER,
  summariseCompanies,
  type Check,
} from "@/lib/place-signals";
import MapHoverSurface from "./map-hover-surface";
import { CHECKS } from "@/lib/place-analysis";

const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 0 });

function CheckRow({
  check,
  signal,
  icon,
  heading,
  sub,
}: {
  check: Check;
  signal?: "attention" | "note";
  icon?: React.ReactNode;
  heading?: string;
  sub?: string;
}) {
  return (
    <details
      className="place-check"
      data-severity={check.severity}
      data-signal={signal}
    >
      <summary>
        {icon}
        <span className="place-check-text">
          <strong>{heading ?? check.label}</strong>
          {!signal && <small>{sub ?? check.summary}</small>}
        </span>
        <ChevronRight size={16} aria-hidden="true" />
      </summary>
      <div className="place-check-body">
        {check.items.map((item) => (
          <div key={item.id} className="place-record">
            <dl className="place-facts">
              {check.items.length > 1 && (
                <dt className="place-item">{item.title}</dt>
              )}
              {item.facts
                .filter(
                  (fact) =>
                    fact.label !== "Apgrūtinājuma veids" ||
                    fact.value.toLocaleLowerCase("lv") !==
                      (check.items.length > 1
                        ? item.title
                        : (heading ?? "")
                      ).toLocaleLowerCase("lv"),
                )
                .map((fact) => (
                  <div
                    key={fact.label}
                    className={
                      fact.value.length > 70 ? "place-fact-wide" : undefined
                    }
                  >
                    <dt>{fact.label}</dt>
                    <dd>{fact.value}</dd>
                  </div>
                ))}
            </dl>
            {item.url && (
              <a
                className="place-document-link"
                href={item.url}
                target="_blank"
                rel="noreferrer"
              >
                Atvērt plānošanas dokumentu{" "}
                <ArrowUpRight size={13} aria-hidden="true" />
              </a>
            )}
            {item.classificationUrl && (
              <p className="place-note">
                Apgrūtinājuma veids:{" "}
                <a
                  href={item.classificationUrl}
                  target="_blank"
                  rel="noreferrer"
                >
                  VZD klasifikators · CC BY 4.0
                </a>
              </p>
            )}
          </div>
        ))}
        {check.limited && (
          <p className="place-note">
            Rādīti pirmie ieraksti; avotā to ir vairāk.
          </p>
        )}
        <MapInfoItem title={`${check.label} · avots un precizitāte`} order={25}>
          {check.caveat && <p className="place-note">{check.caveat}</p>}
          <p className="place-note">
            Avots:{" "}
            {check.source.url ? (
              <a href={check.source.url} target="_blank" rel="noreferrer">
                {check.source.name}
              </a>
            ) : (
              check.source.name
            )}
          </p>
        </MapInfoItem>
      </div>
    </details>
  );
}

/**
 * Everything the public registers say about one point, in the order a person
 * needs it: what stands out, then what was checked and what could not be.
 */
export default function PlaceAnalysisPanel({
  point,
  title,
  companyQuery,
  compact = false,
  hidePropertyFacts = false,
  condensed = false,
}: {
  point: PlacePoint;
  title?: string;
  /** Text the company search understands, e.g. "Rīga, Dzirnavu iela 105". */
  companyQuery?: string;
  /** The parent already names the place, so skip the heading. */
  compact?: boolean;
  hidePropertyFacts?: boolean;
  condensed?: boolean;
}) {
  const [analysis, setAnalysis] = useState<PlaceAnalysis | null>(null);
  const [attempt, setAttempt] = useState(0);
  const key = `${point.lng.toFixed(6)},${point.lat.toFixed(6)}`;
  const [companies, setCompanies] = useState<ReturnType<
    typeof summariseCompanies
  > | null>(null);

  useEffect(() => {
    setCompanies(null);
    if (!companyQuery) return;
    const abort = new AbortController();
    fetch(
      `/api/v1/discovery?${new URLSearchParams({ location: companyQuery, status: "all", sort: "turnover", limit: "50" })}`,
      { signal: abort.signal },
    )
      .then((response) => (response.ok ? response.json() : Promise.reject()))
      .then((body) => {
        if (abort.signal.aborted || !Array.isArray(body.items)) return;
        setCompanies(summariseCompanies(Number(body.total) || 0, body.items));
      })
      .catch(() => {});
    return () => abort.abort();
  }, [companyQuery]);

  useEffect(() => {
    const abort = new AbortController();
    setAnalysis(null);
    void analysePlace(point, abort.signal, setAnalysis).catch(() => {});
    return () => abort.abort();
    // The point object is recreated by the parent; its coordinates identify it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, attempt]);

  const signalChecks = useMemo(
    () =>
      (analysis?.signals ?? []).flatMap((signal) => {
        const check = analysis?.checks.find((c) => c.id === signal.checkId);
        return check ? [{ signal, check }] : [];
      }),
    [analysis],
  );
  const shown = useMemo(
    () => new Set(signalChecks.map(({ check }) => check.id)),
    [signalChecks],
  );
  const groups = useMemo(
    () =>
      GROUP_ORDER.map((group) => {
        const checks = (analysis?.checks ?? []).filter(
          (c) => c.group === group,
        );
        return {
          group,
          found: checks.filter((c) => c.status === "found" && !shown.has(c.id)),
        };
      }).filter((g) => g.found.length > 0),
    [analysis, shown],
  );

  const busy = !analysis || !analysis.finished;
  const facts: { label: string; value: string; hint?: string }[] = [];
  if (!hidePropertyFacts && analysis?.parcel?.area)
    facts.push({
      label: "Zemes vienība",
      value: analysis.parcel.area
        ? `${number.format(analysis.parcel.area)} m²`
        : "—",
      hint: analysis.parcel.reference,
    });
  const year = analysis?.building?.facts.find(
    (f) => f.label === "Būvniecības gads",
  );
  const floors = analysis?.building?.facts.find(
    (f) => f.label === "Virszemes stāvi",
  );
  if (!hidePropertyFacts && analysis?.building && (year || floors))
    facts.push({
      label: "Ēka",
      value: [year?.value, floors ? `${floors.value} st.` : ""]
        .filter(Boolean)
        .join(" · "),
      hint: analysis.building.facts.find((f) => f.label === "Lietojums")?.value,
    });
  if (!hidePropertyFacts && analysis?.energy)
    facts.push({
      label: "Energoklase",
      value: analysis.energy.class,
      hint: analysis.energy.valid
        ? "sertifikāts spēkā"
        : "sertifikāts nav spēkā",
    });
  if (companies && companies.total > 0) {
    const compact = new Intl.NumberFormat("lv-LV", {
      notation: "compact",
      maximumFractionDigits: 1,
    });
    const approx = companies.complete ? "" : "≥ ";
    if (companies.employees != null)
      facts.push({
        label: "Darbinieki adresē",
        value: `${approx}${number.format(companies.employees)}`,
        hint: "aktīvie, pēc pārskatiem",
      });
    if (companies.turnover != null)
      facts.push({
        label: "Apgrozījums adresē",
        value: `${approx}${compact.format(companies.turnover)} €`,
        hint: "aktīvie, pēc pārskatiem",
      });
  }

  return (
    <section className="place" aria-label="Vietas analīze" aria-busy={busy}>
      {!condensed && (
        <header className="place-head">
          <span className="map-eyebrow">Vietas analīze</span>
          {!compact && <h2>{title ?? "Vieta kartē"}</h2>}
          {!compact && !title && (
            <p className="place-coords">
              {point.lat.toFixed(5)}, {point.lng.toFixed(5)}
            </p>
          )}
        </header>
      )}

      {facts.length > 0 && (
        <dl className="place-keys">
          {facts.map((f) => (
            <div key={f.label}>
              <dt>{f.label}</dt>
              <dd>{f.value}</dd>
              {f.hint && <small>{f.hint}</small>}
            </div>
          ))}
        </dl>
      )}

      {busy && (
        <div className="place-progress" role="status">
          <i
            style={{
              width: `${Math.max(4, Math.round(((analysis?.checks.length ?? 0) / CHECKS.length) * 100))}%`,
            }}
          />
          <span>Pārbauda reģistrus…</span>
        </div>
      )}

      <MapHoverSurface
        className="place-findings"
        itemSelector=".place-check > summary"
      >
        {analysis && signalChecks.length > 0 && (
          <div className="place-signals">
            <h3>Svarīgākais</h3>
            {signalChecks.map(({ signal, check }) => (
              <CheckRow
                key={signal.id}
                check={check}
                signal={signal.level}
                icon={
                  signal.level === "attention" ? (
                    <CircleAlert size={18} aria-hidden="true" />
                  ) : (
                    <Info size={18} aria-hidden="true" />
                  )
                }
                heading={signal.title}
                sub={signal.detail}
              />
            ))}
          </div>
        )}
        {groups.length > 0 && (
          <details className="place-more" open={condensed ? undefined : true}>
            <summary>
              Vēl par apkārtni ·{" "}
              {groups.reduce((sum, group) => sum + group.found.length, 0)}
            </summary>
            {groups.map(({ group, found }) => (
              <div className="place-group" key={group}>
                <h3>{group}</h3>
                {found.map((check) => (
                  <CheckRow key={check.id} check={check} />
                ))}
              </div>
            ))}
          </details>
        )}
      </MapHoverSurface>
      {analysis?.finished && (
        <MapInfoItem title="Vietas analīze · avoti un pārklājums" order={20}>
          <p>
            Pārbaudīti {analysis.coverage.answered} no {analysis.coverage.total}{" "}
            avotiem
            {analysis.coverage.outside
              ? ` · ${analysis.coverage.outside} ārpus tvēruma`
              : ""}
            {analysis.coverage.unavailable
              ? ` · ${analysis.coverage.unavailable} nav pieejami`
              : ""}
            .
          </p>
          {analysis.checks
            .filter((check) => check.status === "unavailable")
            .map((check) => (
              <p key={check.id}>{check.label}: avots pašlaik nav pieejams.</p>
            ))}
          <p>
            Informatīvs raksturs. Ieraksta neesamība nav apliecinājums, ka nav
            riska vai ierobežojuma; pārbaudi oficiālajā avotā.
          </p>
          {analysis.coverage.unavailable > 0 && (
            <button type="button" onClick={() => setAttempt((n) => n + 1)}>
              <RefreshCw size={14} aria-hidden="true" /> Pārbaudīt vēlreiz
            </button>
          )}
        </MapInfoItem>
      )}
    </section>
  );
}
