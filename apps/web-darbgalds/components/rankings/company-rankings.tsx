"use client";
import {
  type MetricKey,
  cohortDescription,
  coverageDetails,
  coverageSummary,
  rankingStatusOptions,
  tieNote,
} from "@shared/lib/rankings";
import IndustryPicker from "@shared/components/industry-picker";
import MunicipalityPicker from "@shared/components/municipality-picker";
import CompanyPreview from "../previews/company-preview";
import ScrollResults from "@shared/components/scroll-results";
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
import { useRankingsPage } from "@shared/components/rankings/use-rankings-page";

/** /top: the largest companies by one annual-report figure. */
export default function CompanyRankings() {
  const page = useRankingsPage();
  const { filters, options, optionsError, latest, current, error, update } =
    page;
  const items = (!error && latest?.items) || [];
  const { marked, rowProps } = useMarkedRow(items.length, page.query);
  /** One button brings back everything that failed. */
  function retryAll() {
    if (error) page.retry();
    if (optionsError) page.retryOptions();
  }

  const clearButton = page.clear && (
    <button type="button" className="button" onClick={page.clear}>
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
            options={page.metricOptions}
            onChange={(value) => update({ metric: value as MetricKey })}
          />
          <RailGroup title="Filtri">
            <RailFields>
              <SelectField
                label="Pārskata gads"
                value={page.year}
                options={page.yearOptions}
                onChange={page.chooseYear}
              />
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
                onChange={(code) => update({ municipality: code })}
              />
              <SelectField
                label="Statuss"
                value={filters.status}
                options={rankingStatusOptions}
                onChange={(value) =>
                  update({ status: value === "all" ? "all" : "active" })
                }
              />
            </RailFields>
          </RailGroup>
          <RailActions results="Rādīt sarakstu" onClear={page.clear} />
        </>
      }
    >
      <PaneHeader
        title="TOP uzņēmumi"
        meta={
          page.metric && latest
            ? `${page.metric.label}, ${latest.year}. gads`
            : !error && "Ielādē sarakstu…"
        }
      />
      {(options || latest) && (
        <PaneNote>
          {cohortDescription(filters, options?.municipalities ?? [], latest)}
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
          loading={page.loading}
          hasMore={false}
          onLoadMore={page.retry}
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
