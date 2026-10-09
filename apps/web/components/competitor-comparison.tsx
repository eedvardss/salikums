"use client";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import type { Company, Financial } from "@/lib/types";
import { date, number } from "@/lib/format";
import {
  industryDisplayRows,
  type IndustryComparison,
  type IndustrySort,
} from "@/lib/industry-comparison";
import { isCalendarYearEurReport } from "@/lib/financial";
import { comparisonUrl } from "@/lib/comparison";
import Select from "@/components/select";
import ScrollResults from "./scroll-results";
import PeerBenchmarks from "./peer-benchmarks";
import IndustryRatios from "./industry-ratios";
import layout from "./competitor-comparison.module.css";

const columns: { key: IndustrySort; label: string }[] = [
  { key: "turnover", label: "Apgrozījums, EUR" },
  { key: "profit_after_tax", label: "Peļņa pēc nodokļa, EUR" },
  { key: "margin", label: "Peļņas marža" },
  { key: "employees", label: "Darbinieki" },
];
export default function CompetitorComparison({
  company,
  reports,
}: {
  company: Company;
  reports: Financial[];
}) {
  const years = [
    ...new Set(reports.filter(isCalendarYearEurReport).map((r) => r.year)),
  ].sort((a, b) => b - a);
  const [query, setQuery] = useState({
    year: years[0],
    scope: "class",
    sort: "turnover" as IndustrySort,
    direction: "desc" as "asc" | "desc",
    similar: false,
    offset: 0,
  });
  const [view, setView] = useState<"list" | "ratios">("list");
  const [result, setResult] = useState<IndustryComparison | null>(null);
  const [resultKey, setResultKey] = useState("");
  const [resultScope, setResultScope] = useState("class");
  const [busy, setBusy] = useState(true),
    [error, setError] = useState(""),
    [retry, setRetry] = useState(0);
  const id = company.registration_number;
  const panel = useRef<HTMLDivElement>(null);
  const [reservedPanel, setReservedPanel] = useState({ id, height: 0 });
  const industry = (company.industry || "").replaceAll(".", "");
  const { year, scope, sort, direction, similar, offset } = query;
  const queryKey = JSON.stringify([id, year, scope, sort, direction, similar]);
  // Keep the previous geometry during refresh, but never present its rows as
  // belonging to the newly selected year/filter (including failed requests).
  const stale = result !== null && resultKey !== queryKey;
  useEffect(() => {
    if (!year) {
      setBusy(false);
      return;
    }
    const abort = new AbortController();
    setBusy(true);
    setError("");
    const params = new URLSearchParams({
      year: String(year),
      scope,
      sort,
      direction,
      similar: similar ? "1" : "0",
      offset: String(offset),
    });
    fetch(`/api/v1/companies/${id}/competitors?${params}`, {
      signal: abort.signal,
    })
      .then(async (r) => {
        if (!r.ok) throw Error("Neizdevās ielādēt uzņēmumus.");
        return r.json() as Promise<IndustryComparison>;
      })
      .then((data) => {
        if (offset > 0 && data.has_more && data.items.length === 0)
          throw Error("Nākamie uzņēmumi nav pieejami.");
        if (!abort.signal.aborted) {
          setResult((previous) => ({
            ...data,
            items:
              offset > 0 && previous
                ? [...previous.items, ...data.items]
                : data.items,
          }));
          setResultKey(queryKey);
          setResultScope(scope);
        }
      })
      .catch(() => {
        if (!abort.signal.aborted) setError("Salīdzinājumu neizdevās ielādēt.");
      })
      .finally(() => {
        if (!abort.signal.aborted) setBusy(false);
      });
    return () => abort.abort();
  }, [id, year, scope, sort, direction, similar, offset, retry, queryKey]);
  function change(patch: Partial<typeof query>) {
    if (
      Object.entries(patch).every(
        ([key, value]) => query[key as keyof typeof query] === value,
      )
    )
      return;
    // A smaller result must not shorten the document underneath the reader.
    // Reserve only the measured bounded panel; a new company starts naturally.
    const height = panel.current?.getBoundingClientRect().height || 0;
    if (height > 0) setReservedPanel({ id, height: Math.ceil(height) });
    setBusy(true);
    setQuery((previous) => ({ ...previous, ...patch, offset: 0 }));
  }
  const rows = result ? industryDisplayRows(result) : [];
  const annual = reports.find(
    (r) => r.year === year && isCalendarYearEurReport(r),
  );
  const ownTurnover =
    (!stale ? result?.company.turnover : null) ?? annual?.turnover;
  const canFilterSize = ownTurnover != null && ownTurnover > 0;
  return (
    <section
      className="competitor-comparison"
      aria-labelledby="competitor-title"
    >
      <div className="section-title">
        <div>
          <h2 id="competitor-title">Nozares uzņēmumu salīdzinājums</h2>
          <p className="competitor-caption">
            {year ? `${year}. gada individuālie pārskati · ` : ""}Darbinieki no
            gada pārskata (UR)
          </p>
        </div>
        <div className="centrs-controls">
          {industry.length > 2 && (
            <Select
              label="Nozares tvērums"
              value={scope}
              onValueChange={(v) => change({ scope: v })}
              options={[
                { value: "class", label: "Tā pati nozare" },
                { value: "division", label: "Plašāka nozare" },
              ]}
            />
          )}
          {years.length > 0 && (
            <Select
              label="Konkurentu pārskata gads"
              value={String(year)}
              onValueChange={(v) => change({ year: Number(v) })}
              options={years.map((v) => ({
                value: String(v),
                label: String(v),
              }))}
            />
          )}
        </div>
      </div>
      {year != null && (
        <div
          className={`comparison-view ${layout.views}`}
          role="group"
          aria-label="Nozares salīdzinājuma skats"
        >
          <button
            type="button"
            aria-pressed={view === "list"}
            onClick={() => setView("list")}
          >
            Uzņēmumi
          </button>
          <button
            type="button"
            aria-pressed={view === "ratios"}
            onClick={() => setView("ratios")}
          >
            Rādītāji
          </button>
        </div>
      )}
      <div className="competitor-toolbar">
        <label
          title={
            canFilterSize
              ? "Apgrozījums 50–200% no šī uzņēmuma apgrozījuma."
              : "Filtram vajadzīgs šī uzņēmuma pozitīvs apgrozījums."
          }
        >
          <input
            type="checkbox"
            checked={similar}
            disabled={(!canFilterSize && !similar) || busy}
            onChange={(e) => change({ similar: e.target.checked })}
          />{" "}
          Līdzīgs apgrozījums
          {similar && <span>50–200%</span>}
        </label>
        <span role="status">
          {view === "ratios"
            ? ""
            : busy
              ? "Ielādē…"
              : result && !stale && !result.reason
                ? `${result.items.length} no ${result.total} citiem uzņēmumiem`
                : ""}
        </span>
      </div>
      {view === "ratios" && year != null && (
        <IndustryRatios id={id} year={year} scope={scope} similar={similar} />
      )}
      <div
        ref={panel}
        hidden={view === "ratios"}
        className={layout.panel}
        style={
          {
            "--reserved-result-height": `${reservedPanel.id === id ? reservedPanel.height : 0}px`,
          } as CSSProperties
        }
      >
        <ScrollResults
          label="Uzņēmumu salīdzinājuma tabula"
          className="competitor-results-scroll"
          hasMore={!stale && !!result?.has_more && result.items.length <= 10000}
          loading={busy}
          error={error}
          resetKey={queryKey}
          onLoadMore={() => {
            if (busy) return;
            setBusy(true);
            if (error) setRetry((value) => value + 1);
            else if (result?.has_more && result.items.length <= 10000)
              setQuery((previous) => ({
                ...previous,
                offset: result.items.length,
              }));
          }}
        >
          <div
            className="competitor-result-content"
            style={{ visibility: stale ? "hidden" : undefined }}
            aria-hidden={stale || undefined}
            inert={stale || undefined}
          >
            {!year ? (
              <p className="empty-inline">
                Nav salīdzināmu individuālo gada pārskatu.
              </p>
            ) : result?.reason === "missing_industry" ? (
              <p className="empty-inline">
                Nav nozares koda automātiskai atlasei. Uzņēmumu vari izvēlēties
                pats.
              </p>
            ) : (
              <>
                {result?.benchmarks && (
                  <PeerBenchmarks
                    data={result.benchmarks}
                    onShowRatios={() => setView("ratios")}
                  />
                )}
                <div className="competitor-table-scroll">
                  <table
                    className="competitor-table"
                    aria-label="Uzņēmumu salīdzinājums"
                  >
                    <thead>
                      <tr>
                        <th scope="col" className="competitor-rank">
                          Vieta
                        </th>
                        <th scope="col" className="competitor-company">
                          Uzņēmums
                        </th>
                        {columns.map((col) => (
                          <th
                            key={col.key}
                            scope="col"
                            aria-sort={
                              sort === col.key
                                ? direction === "desc"
                                  ? "descending"
                                  : "ascending"
                                : "none"
                            }
                          >
                            <button
                              className="competitor-sort"
                              disabled={busy}
                              onClick={() =>
                                change({
                                  sort: col.key,
                                  direction:
                                    sort === col.key && direction === "desc"
                                      ? "asc"
                                      : "desc",
                                })
                              }
                            >
                              {col.label}
                              <span aria-hidden="true">
                                {sort === col.key
                                  ? direction === "desc"
                                    ? "↓"
                                    : "↑"
                                  : "↕"}
                              </span>
                            </button>
                          </th>
                        ))}
                        <th scope="col">
                          <span className="sr-only">Salīdzināt</span>
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((row) => {
                        if (row.kind === "gap") {
                          return (
                            <tr
                              key={`gap-${row.from}-${row.to}`}
                              className="competitor-gap"
                            >
                              <td colSpan={columns.length + 3}>
                                {row.from === row.to
                                  ? `${number(row.from)}.`
                                  : `${number(row.from)}.–${number(row.to)}.`}{" "}
                                vieta · vēl {number(row.to - row.from + 1)}{" "}
                                {row.from === row.to ? "uzņēmums" : "uzņēmumi"}
                              </td>
                            </tr>
                          );
                        }
                        const r = row.company;
                        const own = r.registration_number === id;
                        return (
                          <tr key={r.registration_number} data-current={own}>
                            <td className="competitor-rank">
                              {r.rank != null ? `${number(r.rank)}.` : "—"}
                            </td>
                            <th scope="row" className="competitor-company">
                              <a href={`/company/${r.registration_number}`}>
                                {r.name}
                              </a>
                              {own && (
                                <small>
                                  Šis uzņēmums
                                  {r.rank == null ? " · nav atlasē" : ""}
                                </small>
                              )}
                            </th>
                            <td>{number(r.turnover)}</td>
                            <td>{number(r.profit_after_tax)}</td>
                            <td>
                              {r.margin != null
                                ? `${number(r.margin, 1)}%`
                                : "—"}
                            </td>
                            <td>{number(r.employees)}</td>
                            <td>
                              {!own && (
                                <a
                                  className="competitor-compare"
                                  href={comparisonUrl(
                                    id,
                                    r.registration_number,
                                  )}
                                  aria-label={`Salīdzināt ar ${r.name}`}
                                >
                                  Salīdzināt ↗
                                </a>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                {!result && busy && (
                  <div className="competitor-loading" aria-hidden="true" />
                )}
                <span className="competitor-scroll-hint" aria-hidden="true">
                  Ritini horizontāli ↔
                </span>
                {result && !result.items.length && (
                  <p className="empty-inline">
                    {similar
                      ? "Šajā apgrozījuma diapazonā nav citu uzņēmumu."
                      : "Šajā nozarē un gadā nav citu uzņēmumu ar salīdzināmiem pārskatiem."}
                  </p>
                )}
              </>
            )}
          </div>
        </ScrollResults>
      </div>
      {view === "list" &&
        !stale &&
        result?.has_more &&
        result.items.length > 10000 && (
          <p className="empty-inline">
            Lai skatītu pārējos uzņēmumus, precizē nozari vai apgrozījuma
            filtru.
          </p>
        )}
      <div
        className="competitor-footer"
        style={{
          visibility: stale ? "hidden" : undefined,
          display: view === "ratios" ? "none" : undefined,
        }}
        aria-hidden={stale || undefined}
        inert={stale || undefined}
      >
        <a className="text-action" href={comparisonUrl(id)}>
          Izvēlēties citu uzņēmumu ↗
        </a>
        {result && (
          <details className="registry-source">
            <summary>Atlase un avoti</summary>
            <p>
              Aktīvi uzņēmumi{" "}
              {resultScope === "class"
                ? "ar tādu pašu NACE kodu"
                : "tajā pašā NACE divīzijā"}{" "}
              ({result.industry}), kuriem ir izvēlētā gada individuālais EUR
              pārskats par pilnu kalendāro gadu. Vietas aprēķina visā atlasē (
              {number(result.ranked_total)} uzņēmumi), ieskaitot šo uzņēmumu, ja
              tas atbilst atlasei. Kolonnas kārto visu atlasi, ne tikai redzamās
              rindas. Vienādu vērtību gadījumā kārto pēc reģistrācijas numura;
              trūkstošas vērtības ir saraksta beigās. Ja starp redzamajām rindām
              ir izlaistas vietas, tās ielādējas automātiski, ritinot sarakstu.
            </p>
            {result.company_rank_reason && (
              <p>
                Šim uzņēmumam nav vietas atlasē:{" "}
                {result.company_rank_reason === "inactive"
                  ? "tas nav aktīvs."
                  : result.company_rank_reason === "missing_report"
                    ? "nav salīdzināma izvēlētā gada pārskata."
                    : "apgrozījuma filtram nav pozitīva apgrozījuma."}
              </p>
            )}
            <p>
              “Līdzīgs apgrozījums” atlasa uzņēmumus ar 50–200% no šī uzņēmuma
              apgrozījuma. Vienāds NACE kods neapstiprina tiešu konkurenci;
              saistīti uzņēmumi netiek izslēgti.
            </p>
            <p>
              Etalons izmanto visus pārējos atlasītos uzņēmumus, ne tikai
              ielādētās rindas. Šo uzņēmumu aprēķinā neiekļauj. Katram rādītājam
              atsevišķi norādīts uzņēmumu skaits ar zināmu vērtību; trūkstošus
              rādītājus neuzskata par nulli. Mediāna ir vidējā sakārtotā
              vērtība, bet “vidējie 50%” ir 25.–75. procentiles diapazons,
              aprēķināts ar lineāru interpolāciju pozīcijā (n−1) × p. Šī
              uzņēmuma procentile P = 100 × (zemākas vērtības + puse vienādo
              vērtību) / uzņēmumu skaits ar zināmu vērtību. Tā raksturo rādītāja
              vietu atlasē, nevis uzņēmuma kvalitāti; mazās izlasēs etalons ir
              mazāk raksturojošs. Vidējo 50% diapazonu rāda tikai tad, ja
              rādītājs zināms vismaz četriem citiem uzņēmumiem.
            </p>
            <p>
              Peļņas marža = peļņa pēc nodokļa / pozitīvs apgrozījums.
              Darbinieki ir no tā paša gada pārskata, nevis jaunākā VID
              ceturkšņa. Nozares kods nāk no jaunākajiem pieejamajiem VID datiem
              un var neatspoguļot vēsturisko gadu. Avoti: UR gada pārskati un
              VID. Datu kopija: {date(result.snapshot_at)}
            </p>
            <a
              href={`/companies?industry=${result.industry}&year=${result.year}`}
            >
              Visi nozares uzņēmumi ↗
            </a>
          </details>
        )}
      </div>
    </section>
  );
}
