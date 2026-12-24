"use client";
import { useCallback } from "react";
import { useSearchParams } from "next/navigation";
import {
  maximumDiscoveryOffset,
  supportedDiscoveryQuery,
} from "@shared/lib/discovery";
import { number, plural } from "@shared/lib/format";
import CompanyPreview from "../previews/company-preview";
import ScrollResults from "../scroll-results";
import Select from "@shared/components/select";
import {
  queryOffset,
  usePagedResults,
} from "@shared/components/use-paged-results";
import { useMarkedRow } from "../workbench/marked-row";
import PaneHeader from "../workbench/pane-header";
import PaneSearch from "../workbench/pane-search";
import { PaneEmpty, PaneNote } from "../workbench/pane-parts";
import { RailActions } from "../workbench/rail";
import { CompanySections } from "../workbench/section-links";
import Workbench from "../workbench/workbench";
import DiscoveryDataNote from "./data-note";
import {
  DiscoveryExportButton,
  DiscoveryExportMessage,
  useDiscoveryExport,
} from "./export-csv";
import DiscoveryFilters from "./filters";
import DiscoveryTable, { type DiscoveredCompany } from "./results-table";
import { useDiscoveryFilters } from "@shared/components/companies/use-discovery-filters";
import { useDiscoveryOptions } from "@shared/components/companies/use-discovery-options";

type DiscoveryResults = {
  items: DiscoveredCompany[];
  total: number;
  year: number;
  limit: number;
  offset: number;
  snapshot_at: string;
};

const sortOptions = [
  { value: "turnover", label: "Pēc apgrozījuma" },
  { value: "employees", label: "Pēc darbinieku skaita" },
  { value: "wage", label: "Pēc vidējās algas" },
];

const companies = (count: number) =>
  `${number(count)} ${plural(count, "uzņēmums", "uzņēmumi")}`;

/** /companies: filter the register by place, industry, size and status. */
export default function CompanyDiscovery() {
  const rawQuery = useSearchParams().toString();
  const query = supportedDiscoveryQuery(rawQuery);
  const offset = queryOffset(query, maximumDiscoveryOffset);
  const paged = usePagedResults<DiscoveryResults>({
    endpoint: "/api/v1/discovery",
    query,
    startOffset: offset,
    limit: 25,
    maxOffset: maximumDiscoveryOffset,
    itemKey: "registration_number",
    errorMessage: "Neizdevās ielādēt uzņēmumus. Mēģini vēlreiz.",
    invalidQueryMessage: "Pārbaudi ievadītos filtrus un diapazonus.",
    nextPageErrorMessage:
      "Neizdevās ielādēt nākamos uzņēmumus. Mēģini vēlreiz.",
  });
  const { data, busy: loading, error, stale, capped } = paged;
  const filters = useDiscoveryFilters(rawQuery, query);
  const {
    options,
    error: optionsError,
    retry: retryOptions,
  } = useDiscoveryOptions();
  const items = (!stale && data?.items) || [];
  const { marked, rowProps } = useMarkedRow(items.length, query);

  const editing = filters.pending || filters.invalid;
  const total = !stale && data ? data.total : null;
  const exporter = useDiscoveryExport({
    query,
    total,
    limit: options?.export_limit,
    ready: !editing && total != null,
  });
  const loadMore = useCallback(() => {
    if (editing) return;
    if (optionsError) retryOptions();
    else paged.loadMore();
  }, [editing, optionsError, retryOptions, paged.loadMore]);

  return (
    <Workbench
      railLabel="Filtri"
      workLabel="Uzņēmumi"
      preview
      side={
        items[marked] && (
          <CompanyPreview id={items[marked].registration_number} />
        )
      }
      rail={
        <>
          <CompanySections current="companies" />
          <DiscoveryFilters filters={filters} options={options} />
          <RailActions
            results={total != null ? `Rādīt: ${companies(total)}` : "Rādīt"}
            onClear={
              filters.hasPanelFilters || query ? filters.clear : undefined
            }
          />
        </>
      }
    >
      <PaneSearch
        label="Nosaukums vai reģistrācijas numurs"
        placeholder="Nosaukums vai reģistrācijas numurs"
        value={filters.draft.q}
        onChange={(q) => filters.setFilter("q", q)}
        onSubmit={() => filters.apply()}
      />
      <PaneHeader
        title="Uzņēmumi"
        meta={
          total != null ? companies(total) : loading ? "Meklē uzņēmumus…" : ""
        }
      >
        <DiscoveryExportButton exporter={exporter} total={total} />
        <Select
          label="Kārtot uzņēmumus"
          value={filters.draft.sort}
          options={sortOptions}
          onValueChange={(sort) => filters.setFilter("sort", sort, 0)}
        />
      </PaneHeader>
      <DiscoveryExportMessage exporter={exporter} />
      <ScrollResults
        flow
        label="Uzņēmumu atlases rezultāti"
        initialLoading={!data || stale}
        hasMore={!editing && paged.hasMore}
        loading={loading}
        error={error || optionsError}
        onLoadMore={loadMore}
        resetKey={query}
      >
        {data && !stale && !items.length && (
          <PaneEmpty
            title="Nav atbilstošu uzņēmumu"
            actions={
              <button type="button" className="button" onClick={filters.clear}>
                Notīrīt filtrus
              </button>
            }
          >
            Pamēģini plašāku diapazonu vai noņem kādu filtru.
          </PaneEmpty>
        )}
        {data && items.length > 0 && (
          <>
            {offset > 0 && (
              <PaneNote>
                Rezultāti sākot no {number(offset + 1)}. ieraksta.
              </PaneNote>
            )}
            <DiscoveryTable
              companies={items}
              year={data.year}
              rowProps={rowProps}
            />
          </>
        )}
        {capped && (
          <PaneNote>
            Sasniegts atlases ielādes limits. Sašaurini filtrus, lai apskatītu
            pārējos uzņēmumus.
          </PaneNote>
        )}
      </ScrollResults>
      <DiscoveryDataNote options={options} />
    </Workbench>
  );
}
