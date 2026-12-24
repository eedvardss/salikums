"use client";
import { useEffect } from "react";
import { useSearchParams } from "next/navigation";
import {
  type MetricKey,
  type RankingFilters,
  type RankingResult,
  coverageDetails,
  coverageSummary,
  municipalityLabel,
  parseRankingQuery,
  rankingQuery,
  tieNote,
} from "@shared/lib/rankings";
import IndustryPicker from "@shared/components/industry-picker";
import MunicipalityPicker from "@shared/components/municipality-picker";
import CompanyPreview from "../previews/company-preview";
import ScrollResults from "../scroll-results";
import SelectField from "../select-field";
import { useMarkedRow } from "../workbench/marked-row";
import PaneHeader from "../workbench/pane-header";
import { PaneEmpty, PaneNote } from "../workbench/pane-parts";
import {
  RailActions,
  RailChoice,
  RailFields,
  RailGroup,
} from "../workbench/rail";
import { CompanySections } from "../workbench/section-links";
import Workbench from "../workbench/workbench";
import RankingsDataNote from "./data-note";
import RankingsTable from "./rankings-table";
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
  const items = (!error && latest?.items) || [];
  const { marked, rowProps } = useMarkedRow(items.length, query);
  /** One button brings back everything that failed. */
  function retryAll() {
    if (error) retry();
    if (optionsError) retryOptions();
  }

  function update(changes: Partial<RankingFilters>) {
    const next = rankingQuery({ ...filters, ...changes });
    // Native history keeps focus and scroll stable and synchronizes useSearchParams.
    if (next !== query) showInUrl(next);
  }

  const metric =
    options?.metrics.find((option) => option.key === filters.metric) ??
    (latest?.metric.key === filters.metric ? latest.metric : null);
  const clear = query ? () => showInUrl("") : undefined;
  const clearButton = clear && (
    <button type="button" className="button" onClick={clear}>
      Notīrīt filtrus
    </button>
  );

  return (
    <Workbench
      railLabel="Filtri"
      workLabel="TOP uzņēmumi"
      preview
      side={
        items[marked] && (
          <CompanyPreview id={items[marked].registration_number} />
        )
      }
      rail={
        <>
          <CompanySections current="top" />
          <RailChoice
            title="Rādītājs"
            kind="view"
            value={filters.metric}
            options={(options?.metrics ?? (metric ? [metric] : [])).map(
              ({ key, label }) => ({ value: key, label }),
            )}
            onChange={(value) => update({ metric: value as MetricKey })}
          />
          <RailGroup title="Filtri">
            <RailFields>
              <SelectField
                label="Pārskata gads"
                value={
                  filters.year ||
                  // The API picks the year when none is chosen.
                  String(latest?.year ?? options?.default_year ?? "")
                }
                options={(metric?.years ?? options?.years ?? []).map(
                  (year) => ({ value: String(year), label: String(year) }),
                )}
                onChange={(value) =>
                  update({
                    year: value === String(options?.default_year) ? "" : value,
                  })
                }
              />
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
              <SelectField
                label="Statuss"
                value={filters.status}
                options={statusOptions}
                onChange={(value) =>
                  update({ status: value === "all" ? "all" : "active" })
                }
              />
            </RailFields>
          </RailGroup>
          <RailActions results="Rādīt sarakstu" onClear={clear} />
        </>
      }
    >
      <PaneHeader
        title="TOP uzņēmumi"
        meta={
          metric && latest
            ? `${metric.label}, ${latest.year}. gads`
            : !error && "Ielādē sarakstu…"
        }
      />
      {(options || latest) && (
        <PaneNote>
          {cohortDescription(filters, options, latest)}
          {current && `. ${coverageSummary(current)}`}
        </PaneNote>
      )}
      {optionsError && !error && (
        <PaneEmpty
          failed
          title="Filtri nav pieejami"
          actions={
            <button type="button" className="button" onClick={retryAll}>
              Mēģināt vēlreiz
            </button>
          }
        >
          {optionsError}
        </PaneEmpty>
      )}
      {error && (
        <PaneEmpty
          failed
          title="Saraksts nav pieejams"
          actions={
            <>
              <button type="button" className="button" onClick={retryAll}>
                Mēģināt vēlreiz
              </button>
              {clearButton}
            </>
          }
        >
          {error}
        </PaneEmpty>
      )}
      {!error && current && current.items.length === 0 && (
        <PaneEmpty title="Nav ko ierindot" actions={clearButton}>
          Pamēģini citu gadu, plašāku nozari vai visu Latviju.
        </PaneEmpty>
      )}
      {!error && (
        <ScrollResults
          flow
          label="TOP uzņēmumi"
          initialLoading={!latest}
          loading={loading}
          hasMore={false}
          onLoadMore={retry}
        >
          {latest && items.length > 0 && (
            <div inert={!current || undefined}>
              <RankingsTable result={latest} rowProps={rowProps} />
            </div>
          )}
        </ScrollResults>
      )}
      {current && (
        <PaneNote>
          {[tieNote(current), ...coverageDetails(current)]
            .filter(Boolean)
            .join(" ")}
        </PaneNote>
      )}
      <RankingsDataNote
        options={options}
        municipalityCodeSource={current?.basis.municipality_code_source}
      />
    </Workbench>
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
