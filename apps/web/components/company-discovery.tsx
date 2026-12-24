"use client";
import Link from "next/link";
import { discoverySortOptions } from "@shared/lib/discovery";
import { number } from "@shared/lib/format";
import BrowseHeader from "./browse-header";
import DiscoveryDataNote from "./discovery-data-note";
import {
  DiscoveryExportButton,
  DiscoveryExportMessage,
} from "@shared/components/companies/discovery-export";
import exportStyles from "@design/discovery-export.module.css";
import DiscoveryFilterForm from "./discovery-filter-form";
import DiscoveryTable from "./discovery-table";
import ScrollResults from "@shared/components/scroll-results";
import Select from "@shared/components/select";
import { useCompanyDiscovery } from "@shared/components/companies/use-company-discovery";

/** /companies: filter the register by place, industry, size and status. */
export default function CompanyDiscovery() {
  const {
    query,
    offset,
    filters,
    options,
    exporter,
    data,
    stale,
    total,
    loading,
    error,
    hasMore,
    capped,
    loadMore,
  } = useCompanyDiscovery();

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
              options={discoverySortOptions}
              onValueChange={(sort) => filters.setFilter("sort", sort, 0)}
            />
          </div>
        </div>
        <DiscoveryExportMessage exporter={exporter} />
        <ScrollResults
          label="Uzņēmumu atlases rezultāti"
          initialLoading={!data}
          hasMore={hasMore}
          loading={loading}
          error={error}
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
