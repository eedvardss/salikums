"use client";
import { useCallback } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  maximumDiscoveryOffset,
  supportedDiscoveryQuery,
} from "@shared/lib/discovery";
import { number } from "@shared/lib/format";
import BrowseHeader from "./browse-header";
import DiscoveryDataNote from "./discovery-data-note";
import {
  DiscoveryExportButton,
  DiscoveryExportMessage,
  useDiscoveryExport,
} from "./discovery-export";
import exportStyles from "./discovery-export.module.css";
import DiscoveryFilterForm from "./discovery-filter-form";
import DiscoveryTable, { type DiscoveredCompany } from "./discovery-table";
import ScrollResults from "./scroll-results";
import Select from "@shared/components/select";
import { useDiscoveryFilters } from "@shared/components/companies/use-discovery-filters";
import { useDiscoveryOptions } from "@shared/components/companies/use-discovery-options";
import {
  queryOffset,
  usePagedResults,
} from "@shared/components/use-paged-results";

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
    <main id="main" className="browse-page">
      <BrowseHeader title="Uzņēmumi">
        <Link href="/top">TOP uzņēmumi</Link>
      </BrowseHeader>
      <DiscoveryFilterForm filters={filters} options={options} query={query} />
      <div className="browse-results" aria-busy={loading}>
        <div className="browse-results-toolbar company-results-toolbar">
          <p role="status">
            {stale && loading
              ? "Meklē uzņēmumus…"
              : total != null
                ? `${number(total)} uzņēmumi`
                : ""}
          </p>
          <div className={exportStyles.actions}>
            <DiscoveryExportButton exporter={exporter} total={total} />
            <Select
              label="Kārtot uzņēmumus"
              value={filters.draft.sort}
              options={sortOptions}
              onValueChange={(sort) => filters.setFilter("sort", sort, 0)}
            />
          </div>
        </div>
        <DiscoveryExportMessage exporter={exporter} />
        <ScrollResults
          label="Uzņēmumu atlases rezultāti"
          initialLoading={!data}
          hasMore={!editing && paged.hasMore}
          loading={loading}
          error={error || optionsError}
          onLoadMore={loadMore}
          resetKey={query}
        >
          <div
            style={{ visibility: stale ? "hidden" : undefined }}
            aria-hidden={stale || undefined}
            inert={stale || undefined}
          >
            {data && data.items.length === 0 && (
              <NoCompanies onClear={filters.clear} />
            )}
            {data && data.items.length > 0 && (
              <div>
                {offset > 0 && (
                  <p className="funding-context-note">
                    Rezultāti sākot no {number(offset + 1)}. ieraksta.
                  </p>
                )}
                <DiscoveryTable
                  companies={data.items}
                  year={data.year}
                  resetKey={query}
                />
              </div>
            )}
            {capped && (
              <p className="funding-context-note">
                Sasniegts atlases ielādes limits. Sašaurini filtrus, lai
                apskatītu pārējos uzņēmumus.
              </p>
            )}
          </div>
        </ScrollResults>
      </div>
      <DiscoveryDataNote options={options} />
    </main>
  );
}

function NoCompanies({ onClear }: { onClear: () => void }) {
  return (
    <div className="browse-empty">
      <h2>Nav atbilstošu uzņēmumu</h2>
      <p>Pamēģini plašāku diapazonu vai noņem kādu filtru.</p>
      <button type="button" className="text-button" onClick={onClear}>
        Notīrīt filtrus
      </button>
    </div>
  );
}
