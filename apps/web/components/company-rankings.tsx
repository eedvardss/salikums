"use client";
import Link from "next/link";
import {
  type MetricKey,
  cohortDescription,
  coverageDetails,
  coverageSummary,
  rankingStatusOptions,
  tieNote,
} from "@shared/lib/rankings";
import BrowseHeader from "./browse-header";
import styles from "./company-rankings.module.css";
import IndustryPicker from "@shared/components/industry-picker";
import MunicipalityPicker from "@shared/components/municipality-picker";
import RankingsDataNote from "./rankings-data-note";
import RankingsTable from "./rankings-table";
import Select from "@shared/components/select";
import { useRankingsPage } from "@shared/components/rankings/use-rankings-page";

/** /top: the largest companies by one annual-report figure. */
export default function CompanyRankings() {
  const page = useRankingsPage();
  const { filters, options, latest, current, loading, error, clear } = page;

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
        <RankingSelects page={page} />
        <div className={styles.pickers}>
          <IndustryPicker
            loading={!options}
            value={filters.industry}
            options={options?.industries ?? []}
            onChange={page.chooseIndustry}
          />
          <MunicipalityPicker
            loading={!options}
            value={filters.municipality}
            options={options?.municipalities ?? []}
            onChange={(code) => page.update({ municipality: code })}
          />
        </div>
        {clear && <ClearFilters onClick={clear} className={styles.reset} />}
      </form>
      {page.optionsError && (
        <p className="browse-error" role="alert">
          {page.optionsError}{" "}
          <button
            type="button"
            className="text-button"
            onClick={page.retryOptions}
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
            {page.metric?.label ?? "TOP"}
            {latest ? ` · ${latest.year}` : ""}
            {(options || latest) && (
              <span>
                {cohortDescription(
                  filters,
                  options?.municipalities ?? [],
                  latest,
                )}
              </span>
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
            <button type="button" className="text-button" onClick={page.retry}>
              Mēģināt vēlreiz
            </button>
            {clear && (
              <ClearFilters
                onClick={clear}
                className={styles.secondaryAction}
              />
            )}
          </div>
        )}
        {!error && current && current.items.length === 0 && (
          <div className="browse-empty">
            <h2>Nav ko ierindot</h2>
            <p>Pamēģini citu gadu, plašāku nozari vai visu Latviju.</p>
            {clear && <ClearFilters onClick={clear} />}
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
  page,
}: {
  page: ReturnType<typeof useRankingsPage>;
}) {
  const { filters, update } = page;
  return (
    <div className={styles.selects}>
      <Select
        label="Rādītājs"
        showLabel
        value={filters.metric}
        options={page.metricOptions}
        onValueChange={(value) => update({ metric: value as MetricKey })}
      />
      <Select
        label="Pārskata gads"
        showLabel
        value={page.year}
        options={page.yearOptions}
        onValueChange={page.chooseYear}
      />
      <Select
        label="Statuss"
        showLabel
        value={filters.status}
        options={rankingStatusOptions}
        onValueChange={(value) =>
          update({ status: value === "all" ? "all" : "active" })
        }
      />
    </div>
  );
}

function ClearFilters({
  onClick,
  className,
}: {
  onClick: () => void;
  className?: string;
}) {
  return (
    <button
      type="button"
      className={className ? `text-button ${className}` : "text-button"}
      onClick={onClick}
    >
      Notīrīt filtrus
    </button>
  );
}
