"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowRight, ChevronDown } from "lucide-react";
import BrowseHeader from "./browse-header";
import Select from "./select";
import IndustryPicker, { type IndustryOption } from "./industry-picker";
import MunicipalityPicker from "./municipality-picker";
import { date, number } from "@/lib/format";
import {
  type MetricKey,
  type Municipality,
  type RankingFilters,
  type RankingMetric,
  type RankingResult,
  coverageDetails,
  coverageSummary,
  metricValue,
  municipalityLabel,
  parseRankingQuery,
  rankDescription,
  rankLabel,
  rankingQuery,
  shareLabel,
  tieNote,
} from "@/lib/rankings";
import styles from "./company-rankings.module.css";

type Options = {
  metrics: RankingMetric[];
  years: number[];
  default_year: number | null;
  industries: IndustryOption[];
  industry_classification: string;
  industry_source_url: string;
  municipalities: Municipality[];
  classification_years: number[];
  max_limit: number;
  snapshot_at: string;
};

async function failure(response: Response, fallback: string) {
  const body = await response.json().catch(() => null);
  const detail = (body as { detail?: unknown } | null)?.detail;
  return typeof detail === "string" && detail ? detail : fallback;
}

const statusOptions = [
  { value: "active", label: "Aktīvie" },
  { value: "all", label: "Visi statusi" },
];

export default function CompanyRankings() {
  const params = useSearchParams();
  const rawQuery = params.toString();
  const filters = parseRankingQuery(rawQuery);
  const query = rankingQuery(filters);
  const [options, setOptions] = useState<Options | null>(null);
  const [optionsError, setOptionsError] = useState("");
  const [optionsAttempt, setOptionsAttempt] = useState(0);
  const [data, setData] = useState<RankingResult | null>(null);
  const [loadedQuery, setLoadedQuery] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const loading = loadedQuery !== query && !error;

  useEffect(() => {
    // Malformed or default-valued links are rewritten to their canonical form.
    if (rawQuery !== query)
      window.history.replaceState(
        null,
        "",
        "/top" + (query ? "?" + query : ""),
      );
  }, [rawQuery, query]);
  useEffect(() => {
    const abort = new AbortController();
    setOptionsError("");
    fetch("/api/v1/rankings/options", { signal: abort.signal })
      .then(async (response) => {
        if (!response.ok)
          throw new Error(
            await failure(
              response,
              "Neizdevās ielādēt filtrus. Mēģini vēlreiz.",
            ),
          );
        const next = await response.json();
        if (!abort.signal.aborted) setOptions(next);
      })
      .catch((reason) => {
        if (!abort.signal.aborted) setOptionsError(reason.message);
      });
    return () => abort.abort();
  }, [optionsAttempt]);
  useEffect(() => {
    const abort = new AbortController();
    setError("");
    fetch("/api/v1/rankings" + (query ? "?" + query : ""), {
      signal: abort.signal,
    })
      .then(async (response) => {
        if (!response.ok)
          throw new Error(
            await failure(
              response,
              response.status === 422
                ? "Pārbaudi izvēlētos filtrus."
                : "Neizdevās ielādēt sarakstu. Mēģini vēlreiz.",
            ),
          );
        const next = (await response.json()) as RankingResult;
        if (abort.signal.aborted) return;
        setData(next);
        setLoadedQuery(query);
      })
      .catch((reason) => {
        if (!abort.signal.aborted)
          setError(
            reason instanceof TypeError
              ? "Neizdevās ielādēt sarakstu. Mēģini vēlreiz."
              : reason.message,
          );
      });
    return () => abort.abort();
  }, [query, attempt]);

  function update(changes: Partial<RankingFilters>) {
    const next = rankingQuery({ ...filters, ...changes });
    if (next === query) return;
    // Native history keeps focus and scroll stable and synchronizes useSearchParams.
    window.history.replaceState(null, "", "/top" + (next ? "?" + next : ""));
  }

  const metric =
    options?.metrics.find((m) => m.key === filters.metric) ??
    (data?.metric.key === filters.metric ? data.metric : null);
  const shown = data && loadedQuery === query ? data : null;
  const result = shown ?? data;
  const max =
    result?.items.reduce((m, item) => Math.max(m, item.share ?? 0), 0) || 0;
  const changed = query !== "";

  return (
    <main id="main" className={`browse-page ${styles.page}`}>
      <BrowseHeader title="TOP uzņēmumi">
        <Link href="/companies">Uzņēmumu atlase</Link>
        <Link href="/screening">Pārbaudīt sarakstu (līdz 50)</Link>
        <Link href="/saved">Saglabātie</Link>
      </BrowseHeader>
      <form
        className={styles.controls}
        role="search"
        aria-label="TOP uzņēmumu kohorta"
        onSubmit={(event) => event.preventDefault()}
      >
        <div className={styles.selects}>
          <Select
            label="Rādītājs"
            showLabel
            value={filters.metric}
            options={(options?.metrics ?? (metric ? [metric] : [])).map(
              (m) => ({
                value: m.key,
                label: m.label,
              }),
            )}
            onValueChange={(value) => update({ metric: value as MetricKey })}
          />
          <Select
            label="Pārskata gads"
            showLabel
            value={
              filters.year ||
              String(result?.year ?? options?.default_year ?? "")
            }
            options={(options?.years ?? []).map((year) => ({
              value: String(year),
              label: String(year),
            }))}
            onValueChange={(value) =>
              update({
                year: value === String(options?.default_year) ? "" : value,
              })
            }
          />
          <Select
            label="Statuss"
            showLabel
            value={filters.status}
            options={statusOptions}
            onValueChange={(value) =>
              update({ status: value === "all" ? "all" : "active" })
            }
          />
        </div>
        <div className={styles.pickers}>
          <IndustryPicker
            loading={!options}
            value={filters.industry}
            options={options?.industries ?? []}
            onChange={(value) =>
              update({ industry: value.replaceAll(".", "") })
            }
          />
          <MunicipalityPicker
            loading={!options}
            value={filters.municipality}
            options={options?.municipalities ?? []}
            onChange={(code) => update({ municipality: code })}
          />
        </div>
        {changed && (
          <button
            type="button"
            className={`text-button ${styles.reset}`}
            onClick={() => window.history.replaceState(null, "", "/top")}
          >
            Notīrīt filtrus
          </button>
        )}
      </form>
      {optionsError && (
        <p className="browse-error" role="alert">
          {optionsError}{" "}
          <button
            type="button"
            className="text-button"
            onClick={() => setOptionsAttempt((value) => value + 1)}
          >
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      <section
        className={`browse-results ${styles.results}`}
        aria-busy={loading}
        aria-labelledby="ranking-heading"
      >
        <header className={styles.resultsHeader}>
          <h2 id="ranking-heading">
            {metric?.label ?? "TOP"}
            {result ? ` · ${result.year}` : ""}
            {(options || result) && (
              <span>
                {[
                  filters.industry
                    ? result?.industry?.code === filters.industry &&
                      result.industry.name
                      ? `${result.industry.name} (NACE ${filters.industry})`
                      : `NACE ${filters.industry}`
                    : "Visas nozares",
                  municipalityLabel(
                    filters.municipality
                      ? (options?.municipalities.find(
                          (m) => m.code === filters.municipality,
                        ) ??
                          (result?.municipality?.code === filters.municipality
                            ? result.municipality
                            : { code: filters.municipality, name: null }))
                      : null,
                  ),
                  filters.status === "active"
                    ? "aktīvie uzņēmumi"
                    : "visi statusi",
                ].join(" · ")}
              </span>
            )}
          </h2>
          <div role="status" aria-live="polite" className={styles.coverage}>
            {error ? null : loading ? (
              <p>Ielādē sarakstu…</p>
            ) : shown ? (
              <>
                <p className={styles.summary}>{coverageSummary(shown)}</p>
                {coverageDetails(shown).map((line) => (
                  <p key={line}>{line}</p>
                ))}
              </>
            ) : null}
          </div>
        </header>
        {error && (
          <div className="browse-empty" role="alert">
            <h2>Saraksts nav pieejams</h2>
            <p>{error}</p>
            <button
              type="button"
              className="text-button"
              onClick={() => setAttempt((value) => value + 1)}
            >
              Mēģināt vēlreiz
            </button>
            {changed && (
              <button
                type="button"
                className={`text-button ${styles.secondaryAction}`}
                onClick={() => window.history.replaceState(null, "", "/top")}
              >
                Notīrīt filtrus
              </button>
            )}
          </div>
        )}
        {!error && result && result.items.length === 0 && shown && (
          <div className="browse-empty">
            <h2>Nav ko ierindot</h2>
            <p>Pamēģini citu gadu, plašāku nozari vai visu Latviju.</p>
            {changed && (
              <button
                type="button"
                className="text-button"
                onClick={() => window.history.replaceState(null, "", "/top")}
              >
                Notīrīt filtrus
              </button>
            )}
          </div>
        )}
        {!error && !result && (
          <ol className={styles.skeleton} aria-hidden="true">
            {Array.from({ length: 8 }, (_, index) => (
              <li key={index} />
            ))}
          </ol>
        )}
        {!error && result && result.items.length > 0 && (
          <div
            className={styles.tableWrap}
            data-stale={!shown || undefined}
            inert={!shown || undefined}
          >
            <table className={styles.table}>
              <caption className="sr-only">
                {result.metric.label} · {result.year}. gada individuālie
                pārskati EUR; vienādām vērtībām dalīta vieta
              </caption>
              <thead>
                <tr>
                  <th scope="col">Vieta</th>
                  <th scope="col">Uzņēmums</th>
                  <th scope="col">
                    {result.metric.label} · {result.year}
                  </th>
                  {result.metric.share && (
                    <th scope="col" className={styles.shareHeading}>
                      Daļa kohortā
                    </th>
                  )}
                </tr>
              </thead>
              <tbody>
                {result.items.map((item) => (
                  <tr key={item.registration_number}>
                    <td className={styles.rank} title={rankDescription(item)}>
                      <span aria-hidden="true">{rankLabel(item)}</span>
                      <span className="sr-only">{rankDescription(item)}</span>
                    </td>
                    <td>
                      <Link
                        className={styles.name}
                        href={`/company/${item.registration_number}`}
                      >
                        {item.name}
                        <ArrowRight size={14} aria-hidden="true" />
                      </Link>
                      <p className={styles.meta}>
                        {item.industry ? (
                          <span
                            title={
                              item.industry_year
                                ? `VID ${item.industry_year}. gada ieraksts`
                                : undefined
                            }
                          >
                            NACE {item.industry}
                            {item.industry_name
                              ? ` · ${item.industry_name}`
                              : ""}
                          </span>
                        ) : (
                          <span>Bez VID NACE koda</span>
                        )}
                        {item.territory && <span>{item.territory}</span>}
                        {item.status !== "active" && <span>Neaktīvs</span>}
                      </p>
                    </td>
                    <td className={styles.value}>
                      {metricValue(item.value, result.metric.unit)}
                    </td>
                    {result.metric.share && (
                      <td className={styles.share}>
                        {item.share != null && (
                          <>
                            <span>{shareLabel(item.share)}</span>
                            <span className={styles.bar} aria-hidden="true">
                              <span
                                style={{
                                  width: `${max ? Math.max((item.share / max) * 100, 1) : 0}%`,
                                }}
                              />
                            </span>
                          </>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
            {shown && tieNote(shown) && (
              <p className={styles.note}>{tieNote(shown)}</p>
            )}
          </div>
        )}
      </section>
      <details className="browse-method company-data-note">
        <summary>
          Par datiem <ChevronDown size={12} aria-hidden="true" />
        </summary>
        <p>
          Vietas piešķirtas pēc standarta sacensību principa: vienādām vērtībām
          ir vienāda vieta, nākamā vieta tiek izlaista (1, 2, =2, 4). Dalītu
          vietu apzīmē „=”. Vienādu vērtību secība ir pēc reģistrācijas numura
          un neko neizsaka. Sarakstā ir līdz {options?.max_limit ?? 100}{" "}
          uzņēmumiem.
        </p>
        <p>
          Rādītāji ir no izvēlētā kalendārā gada pēdējā iesniegtā individuālā
          gada pārskata EUR. Konsolidētie pārskati, citas valūtas un pārskati
          par citu periodu netiek salīdzināti. Trūkstoša vērtība netiek aizstāta
          ar nulli, un šādi uzņēmumi netiek ierindoti; nulle ir vērtība. Peļņa
          ir peļņa vai zaudējumi pēc uzņēmumu ienākuma nodokļa; darbinieki —
          pārskatā norādītais vidējais skaits. Daļa kohortā ir uzņēmuma vērtība
          pret visu ierindoto kohortas uzņēmumu summu (apgrozījumam, aktīviem un
          darbiniekiem; peļņai un pašu kapitālam, kas var būt negatīvi, daļu
          nerēķinām). Josla salīdzina daļu ar lielāko daļu sarakstā.
        </p>
        <p>
          Nozare ir VID norādītais pamatdarbības NACE kods no uzņēmuma jaunākā
          VID gada nodokļu ieraksta
          {options?.classification_years.length === 2
            ? ` (${options.classification_years[0]}.–${options.classification_years[1]}. gads)`
            : ""}
          , nevis no izvēlētā pārskata gada. Klasifikatora redakcija avotā nav
          norādīta; kodi netiek pārveidoti. Nosaukumi ir no{" "}
          <a
            href={
              options?.industry_source_url ||
              "https://data.gov.lv/dati/dataset/nace21"
            }
            target="_blank"
            rel="noreferrer"
          >
            CSP {options?.industry_classification || "NACE 2.1"} vārdnīcas
          </a>
          . Uzņēmumi bez VID ieraksta nav nevienā nozarē.
        </p>
        <p>
          Pašvaldību nosaka VID norādītais juridiskās adreses ATVK kods no tā
          paša VID ieraksta (pirmie trīs cipari apzīmē valstspilsētu vai
          novadu), nevis adreses teksts. Ja uzņēmums pēc tam mainījis adresi,
          pašreizējā adrese var būt citā pašvaldībā. Pašvaldības nosaukums ņemts
          no UR juridiskajām adresēm ar šo kodu un rādīts, ja tam atbilst vismaz
          80 % adrešu. Uzņēmumi bez VID ATVK koda neparādās nevienas pašvaldības
          sarakstā.
          {shown?.basis.municipality_code_source === "source_records"
            ? " Atlases indekss vēl nav pārbūvēts, tāpēc kods šobrīd tiek nolasīts tieši no VID ieraksta: rezultāts ir tas pats, tikai ielāde ir lēnāka."
            : ""}
        </p>
        <p>
          „Aktīvie” ir uzņēmumi, kas reģistrā ir aktīvi datu kopijas brīdī.
          „Visi statusi” iekļauj arī likvidētos un citādi neaktīvos uzņēmumus,
          kas iesnieguši attiecīgā gada pārskatu.
        </p>
        <p>
          Vietējā uzņēmumu datu kopija: {date(options?.snapshot_at)}.{" "}
          <a
            href="https://data.gov.lv/dati/dataset/gada-parskati"
            target="_blank"
            rel="noreferrer"
          >
            UR gada pārskati ↗
          </a>{" "}
          ·{" "}
          <a
            href="https://data.gov.lv/dati/dataset/komersantu-ieprieksejos-tris-taksacijas-gados-samaksato-vid-administreto-nodoklu-kopsummas"
            target="_blank"
            rel="noreferrer"
          >
            VID gada nodokļu dati (NACE, ATVK) ↗
          </a>
        </p>
      </details>
    </main>
  );
}
