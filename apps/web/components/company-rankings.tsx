"use client";
import { useEffect } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  type MetricKey,
  type RankingFilters,
  type RankingMetric,
  type RankingResult,
  coverageDetails,
  coverageSummary,
  municipalityLabel,
  parseRankingQuery,
  rankingQuery,
  tieNote,
} from "@shared/lib/rankings";
import BrowseHeader from "./browse-header";
import styles from "./company-rankings.module.css";
import IndustryPicker from "@shared/components/industry-picker";
import MunicipalityPicker from "@shared/components/municipality-picker";
import RankingsDataNote from "./rankings-data-note";
import RankingsTable from "./rankings-table";
import Select from "@shared/components/select";
import {
  type RankingOptions,
  useRankingOptions,
  useRankingResult,
} from "@shared/components/rankings/use-company-rankings";

const statusOptions = [
  { value: "active", label: "Aktīvie" },
  { value: "all", label: "Visi statusi" },
];

const showInUrl = (query: string) =>
  window.history.replaceState(null, "", "/top" + (query ? "?" + query : ""));

/** /top: the largest companies by one annual-report figure. */
export default function CompanyRankings() {
  const rawQuery = useSearchParams().toString();
  const filters = parseRankingQuery(rawQuery);
  const query = rankingQuery(filters);
  useEffect(() => {
    // Malformed or default-valued links are rewritten to their canonical form.
    if (rawQuery !== query) showInUrl(query);
  }, [rawQuery, query]);
  const {
    options,
    error: optionsError,
    retry: retryOptions,
  } = useRankingOptions();
  const { latest, current, loading, error, retry } = useRankingResult(query);

  function update(changes: Partial<RankingFilters>) {
    const next = rankingQuery({ ...filters, ...changes });
    // Native history keeps focus and scroll stable and synchronizes useSearchParams.
    if (next !== query) showInUrl(next);
  }

  const metric =
    options?.metrics.find((option) => option.key === filters.metric) ??
    (latest?.metric.key === filters.metric ? latest.metric : null);
  const filtered = query !== "";

  return (
    <main id="main" className={`browse-page ${styles.page}`}>
      <BrowseHeader title="TOP uzņēmumi">
        <Link href="/companies">Uzņēmumu atlase</Link>
      </BrowseHeader>
      <form
        className={styles.controls}
        role="search"
        aria-label="TOP uzņēmumu kohorta"
        onSubmit={(event) => event.preventDefault()}
      >
        <RankingSelects
          filters={filters}
          options={options}
          metric={metric}
          shownYear={latest?.year}
          onChange={update}
        />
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
        {filtered && <ClearFilters className={styles.reset} />}
      </form>
      {optionsError && (
        <p className="browse-error" role="alert">
          {optionsError}{" "}
          <button type="button" className="text-button" onClick={retryOptions}>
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
            {latest ? ` · ${latest.year}` : ""}
            {(options || latest) && (
              <span>{cohortDescription(filters, options, latest)}</span>
            )}
          </h2>
          <div role="status" aria-live="polite" className={styles.coverage}>
            {loading && <p>Ielādē sarakstu…</p>}
            {!loading && !error && current && (
              <>
                <p className={styles.summary}>{coverageSummary(current)}</p>
                {coverageDetails(current).map((line) => (
                  <p key={line}>{line}</p>
                ))}
              </>
            )}
          </div>
        </header>
        {error && (
          <div className="browse-empty" role="alert">
            <h2>Saraksts nav pieejams</h2>
            <p>{error}</p>
            <button type="button" className="text-button" onClick={retry}>
              Mēģināt vēlreiz
            </button>
            {filtered && <ClearFilters className={styles.secondaryAction} />}
          </div>
        )}
        {!error && current && current.items.length === 0 && (
          <div className="browse-empty">
            <h2>Nav ko ierindot</h2>
            <p>Pamēģini citu gadu, plašāku nozari vai visu Latviju.</p>
            {filtered && <ClearFilters />}
          </div>
        )}
        {!error && !latest && (
          <ol className={styles.skeleton} aria-hidden="true">
            {Array.from({ length: 8 }, (_, index) => (
              <li key={index} />
            ))}
          </ol>
        )}
        {!error && latest && latest.items.length > 0 && (
          <div
            className={styles.tableWrap}
            data-stale={!current || undefined}
            inert={!current || undefined}
          >
            <RankingsTable result={latest} />
            {current && tieNote(current) && (
              <p className={styles.note}>{tieNote(current)}</p>
            )}
          </div>
        )}
      </section>
      <RankingsDataNote
        options={options}
        municipalityCodeSource={current?.basis.municipality_code_source}
      />
    </main>
  );
}

function RankingSelects({
  filters,
  options,
  metric,
  shownYear,
  onChange,
}: {
  filters: RankingFilters;
  options: RankingOptions | null;
  /** The chosen metric, once its details are known. */
  metric: RankingMetric | null;
  /** The year of the listed ranking: the API picks one when none is chosen. */
  shownYear?: number;
  onChange: (changes: Partial<RankingFilters>) => void;
}) {
  return (
    <div className={styles.selects}>
      <Select
        label="Rādītājs"
        showLabel
        value={filters.metric}
        options={(options?.metrics ?? (metric ? [metric] : [])).map(
          ({ key, label }) => ({ value: key, label }),
        )}
        onValueChange={(value) => onChange({ metric: value as MetricKey })}
      />
      <Select
        label="Pārskata gads"
        showLabel
        value={filters.year || String(shownYear ?? options?.default_year ?? "")}
        options={(metric?.years ?? options?.years ?? []).map((year) => ({
          value: String(year),
          label: String(year),
        }))}
        onValueChange={(value) =>
          onChange({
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
          onChange({ status: value === "all" ? "all" : "active" })
        }
      />
    </div>
  );
}

function ClearFilters({ className }: { className?: string }) {
  return (
    <button
      type="button"
      className={className ? `text-button ${className}` : "text-button"}
      onClick={() => showInUrl("")}
    >
      Notīrīt filtrus
    </button>
  );
}

/** "Visas nozares · Visa Latvija · aktīvie uzņēmumi": who is being compared. */
function cohortDescription(
  filters: RankingFilters,
  options: RankingOptions | null,
  result: RankingResult | null,
) {
  return [
    industryText(filters.industry, result),
    municipalityText(filters.municipality, options, result),
    filters.status === "active" ? "aktīvie uzņēmumi" : "visi statusi",
  ].join(" · ");
}

function industryText(code: string, result: RankingResult | null) {
  if (!code) return "Visas nozares";
  const name = result?.industry?.code === code && result.industry.name;
  return name ? `${name} (NACE ${code})` : `NACE ${code}`;
}

function municipalityText(
  code: string,
  options: RankingOptions | null,
  result: RankingResult | null,
) {
  if (!code) return municipalityLabel(null);
  const listed = options?.municipalities.find((option) => option.code === code);
  const loaded =
    result?.municipality?.code === code ? result.municipality : null;
  return municipalityLabel(listed ?? loaded ?? { code, name: null });
}
