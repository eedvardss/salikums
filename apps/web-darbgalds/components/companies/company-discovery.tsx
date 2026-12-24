"use client";
import { discoverySortOptions } from "@shared/lib/discovery";
import { companies } from "@shared/lib/discovery-export";
import { number } from "@shared/lib/format";
import CompanyPreview from "../previews/company-preview";
import ScrollResults from "@shared/components/scroll-results";
import Select from "@shared/components/select";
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
} from "@shared/components/companies/discovery-export";
import DiscoveryFilters from "./filters";
import DiscoveryTable from "./results-table";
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
  const items = (!stale && data?.items) || [];
  const { marked, rowProps } = useMarkedRow(items.length, query);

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
          options={discoverySortOptions}
          onValueChange={(sort) => filters.setFilter("sort", sort, 0)}
        />
      </PaneHeader>
      <DiscoveryExportMessage exporter={exporter} />
      <ScrollResults
        flow
        label="Uzņēmumu atlases rezultāti"
        initialLoading={!data || stale}
        hasMore={hasMore}
        loading={loading}
        error={error}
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
