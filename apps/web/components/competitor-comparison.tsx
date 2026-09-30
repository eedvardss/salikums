"use client";
import { useEffect, useState } from "react";
import type { Company, Financial } from "@/lib/types";
import { date, number } from "@/lib/format";
import Select from "@/components/select";

type Sort = "turnover" | "profit_after_tax" | "margin" | "employees";
type Peer = {
  registration_number: string;
  name: string;
  industry: string | null;
  industry_year: string | null;
  turnover: number | null;
  profit_after_tax: number | null;
  margin: number | null;
  employees: number | null;
  report_id: string | null;
};
type Result = {
  company: Peer;
  items: Peer[];
  year: number;
  industry: string;
  total: number;
  snapshot_at: string;
  has_more: boolean;
  reason?: string;
};
const columns: { key: Sort; label: string }[] = [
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
    ...new Set(
      reports
        .filter(
          (r) =>
            ["UGP", "individual"].includes(r.type) &&
            r.currency === "EUR" &&
            r.period_start === `${r.year}-01-01` &&
            r.period_end === `${r.year}-12-31`,
        )
        .map((r) => r.year),
    ),
  ].sort((a, b) => b - a);
  const [query, setQuery] = useState({
    year: years[0],
    scope: "class",
    sort: "turnover" as Sort,
    direction: "desc" as "asc" | "desc",
    similar: false,
    offset: 0,
  });
  const [result, setResult] = useState<Result | null>(null);
  const [busy, setBusy] = useState(true),
    [error, setError] = useState(""),
    [retry, setRetry] = useState(0);
  const id = company.registration_number;
  const industry = (company.industry || "").replaceAll(".", "");
  const { year, scope, sort, direction, similar, offset } = query;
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
        return r.json() as Promise<Result>;
      })
      .then((data) => {
        if (!abort.signal.aborted)
          setResult((previous) => ({
            ...data,
            items:
              offset > 0 && previous
                ? [...previous.items, ...data.items]
                : data.items,
          }));
      })
      .catch(() => {
        if (!abort.signal.aborted) setError("Salīdzinājumu neizdevās ielādēt.");
      })
      .finally(() => {
        if (!abort.signal.aborted) setBusy(false);
      });
    return () => abort.abort();
  }, [id, year, scope, sort, direction, similar, offset, retry]);
  function change(patch: Partial<typeof query>) {
    if (
      Object.entries(patch).every(
        ([key, value]) => query[key as keyof typeof query] === value,
      )
    )
      return;
    setResult(null);
    setBusy(true);
    setQuery((previous) => ({ ...previous, ...patch, offset: 0 }));
  }
  const rows = result ? [result.company, ...result.items] : [];
  const annual = reports.find(
    (r) =>
      r.year === year &&
      ["UGP", "individual"].includes(r.type) &&
      r.currency === "EUR" &&
      r.period_start === `${year}-01-01` &&
      r.period_end === `${year}-12-31`,
  );
  const ownTurnover = result?.company.turnover ?? annual?.turnover;
  const canFilterSize = ownTurnover != null && ownTurnover > 0;
  const compare = (right?: string) =>
    `/compare?left=${id}${right ? `&right=${right}` : ""}`;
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
          {busy
            ? "Ielādē…"
            : result && !result.reason
              ? `${result.items.length} no ${result.total} citiem uzņēmumiem`
              : ""}
        </span>
      </div>
      <div aria-busy={busy}>
        {error && (
          <p className="empty-inline" role="alert">
            {error}{" "}
            <button
              className="text-action"
              onClick={() => setRetry((n) => n + 1)}
            >
              Mēģināt vēlreiz
            </button>
          </p>
        )}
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
            <div
              className="competitor-table-scroll"
              tabIndex={0}
              aria-label="Uzņēmumu salīdzinājuma tabula"
            >
              <table
                className="competitor-table"
                aria-label="Uzņēmumu salīdzinājums"
              >
                <thead>
                  <tr>
                    <th scope="col">Uzņēmums</th>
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
                  {rows.map((r) => {
                    const own = r.registration_number === id;
                    return (
                      <tr key={r.registration_number} data-current={own}>
                        <th scope="row">
                          <a href={`/company/${r.registration_number}`}>
                            {r.name}
                          </a>
                          {own && <small>Šis uzņēmums</small>}
                        </th>
                        <td>{number(r.turnover)}</td>
                        <td>{number(r.profit_after_tax)}</td>
                        <td>
                          {r.margin != null ? `${number(r.margin, 1)}%` : "—"}
                        </td>
                        <td>{number(r.employees)}</td>
                        <td>
                          {!own && (
                            <a
                              className="competitor-compare"
                              href={compare(r.registration_number)}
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
            {result?.has_more && (
              <button
                className="text-action competitor-more"
                disabled={busy || !!error}
                onClick={() =>
                  setQuery((previous) => ({
                    ...previous,
                    offset: result.items.length,
                  }))
                }
              >
                {busy ? "Ielādē…" : "Rādīt vēl 10"}
              </button>
            )}
          </>
        )}
      </div>
      <div className="competitor-footer">
        <a className="text-action" href={compare()}>
          Izvēlēties citu uzņēmumu ↗
        </a>
        {result && (
          <details className="registry-source">
            <summary>Atlase un avoti</summary>
            <p>
              Aktīvi uzņēmumi{" "}
              {scope === "class"
                ? "ar tādu pašu NACE kodu"
                : "tajā pašā NACE divīzijā"}{" "}
              ({result.industry}), kuriem ir izvēlētā gada individuālais EUR
              pārskats par pilnu kalendāro gadu. Šis uzņēmums vienmēr ir pirmajā
              rindā; kolonnas kārto pārējos uzņēmumus visā atlasē, ne tikai
              redzamās rindas. Trūkstošas vērtības ir saraksta beigās.
            </p>
            <p>
              “Līdzīgs apgrozījums” atlasa uzņēmumus ar 50–200% no šī uzņēmuma
              apgrozījuma. Vienāds NACE kods neapstiprina tiešu konkurenci;
              saistīti uzņēmumi netiek izslēgti.
            </p>
            <p>
              Peļņas marža = peļņa pēc nodokļa / pozitīvs apgrozījums.
              Darbinieki ir no tā paša gada pārskata, nevis jaunākā VID
              ceturkšņa. Nozares kods nāk no jaunākajiem pieejamajiem VID datiem
              un var neatspoguļot vēsturisko gadu. Avoti: UR gada pārskati un
              VID. Datu kopija: {date(result.snapshot_at)}.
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
