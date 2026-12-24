"use client";

import Link from "next/link";
import { date, number, plural } from "@shared/lib/format";
import { contractCoverage } from "@shared/lib/contracts";
import { DayGroup } from "../ledger/ledger";
import ContractPreview from "../previews/contract-preview";
import ScrollResults from "@shared/components/scroll-results";
import {
  type ContractResults,
  contractRoles,
  useContractSearch,
} from "@shared/components/procurement/use-contract-search";
import { useMarkedRow } from "../workbench/marked-row";
import PaneHeader from "../workbench/pane-header";
import { PaneEmpty, PaneNote } from "../workbench/pane-parts";
import PaneSearch from "../workbench/pane-search";
import { RailActions, RailChoice, RailContext } from "../workbench/rail";
import { ProcurementSections } from "../workbench/section-links";
import Workbench from "../workbench/workbench";
import ContractRow from "./contract-row";

/** /procurement: published contract documents, latest first. */
export default function Contracts() {
  const search = useContractSearch();
  const { q, role, company, offset, edit, apply, clear, data, error, stale } =
    search;
  const rows = stale ? [] : search.rows;
  const { marked, rowProps } = useMarkedRow(rows.length, search.query);
  return (
    <Workbench
      railLabel="Filtri"
      workLabel="Līgumi"
      preview
      side={rows[marked] && <ContractPreview item={rows[marked]} />}
      rail={
        <>
          <ProcurementSections current="contracts" />
          {company && (
            <RailContext
              title="Uzņēmums"
              clearLabel="Visi uzņēmumi"
              onClear={() => apply({ company: "" })}
            >
              <Link href={`/company/${company}`}>
                {search.companyName || company}
              </Link>
            </RailContext>
          )}
          <RailChoice
            title={company ? "Uzņēmuma loma" : "Atrasts kā"}
            value={role}
            onChange={(value) => apply({ role: value })}
            options={contractRoles}
          />
          <RailActions results="Rādīt līgumus" onClear={clear} />
        </>
      }
    >
      <PaneSearch
        label="Meklēt iepirkumu vai uzņēmumu"
        placeholder="Iepirkums, uzņēmums, numurs"
        value={q}
        onChange={edit}
        onSubmit={() => apply()}
      />
      <PaneHeader
        title="Līgumu dokumenti"
        meta={
          data && !stale
            ? `${number(data.total)} ${plural(data.total, "ieraksts", "ieraksti")}, jaunākie vispirms`
            : error
              ? ""
              : "Ielādē līgumu dokumentus…"
        }
      />
      <ScrollResults
        flow
        label="Iepirkumu meklēšanas rezultāti"
        initialLoading={!data || stale}
        hasMore={search.hasMore}
        loading={search.loading}
        error={error}
        onLoadMore={search.loadMore}
        resetKey={search.query}
      >
        {data && !stale && !rows.length && (
          <PaneEmpty title="Ieraksti nav atrasti">
            {search.tooShort ?? "Mēģini citu nosaukumu vai uzņēmuma lomu."}
          </PaneEmpty>
        )}
        {offset > 0 && rows.length > 0 && (
          <PaneNote>
            Rezultāti sākot no {number(offset + 1)}. ieraksta.
          </PaneNote>
        )}
        {!stale &&
          search.days.map(({ key, heading, aside, items }) => (
            <DayGroup key={key} heading={heading} aside={aside}>
              {items.map((item) => (
                <ContractRow
                  item={item}
                  key={item.id}
                  rowProps={rowProps(rows.indexOf(item))}
                />
              ))}
            </DayGroup>
          ))}
        {search.capped && (
          <PaneNote>
            Sasniegts atlases ielādes limits. Sašaurini meklējumu, lai apskatītu
            pārējos ierakstus.
          </PaneNote>
        )}
      </ScrollResults>
      <ContractsDataNote data={data} />
    </Workbench>
  );
}

function ContractsDataNote({ data }: { data: ContractResults | null }) {
  return (
    <details className="data-note">
      <summary>Par datiem un avotiem</summary>
      <p>
        Dokumenta summa nav izmaksātais finansējums; grozījumi ir atsevišķi
        dokumenti.
      </p>
      <p>{contractCoverage(data?.coverage_note)}</p>
      {data && (
        <p>
          {data.snapshot_at && (
            <>Vietējās kopijas datums: {date(data.snapshot_at)} </>
          )}
          <a href={data.source_url} target="_blank" rel="noreferrer">
            IUB / EIS atvērtie dati
          </a>{" "}
          · <Link href="/sources">Visi datu avoti</Link>
        </p>
      )}
    </details>
  );
}
