"use client";

import { useCallback } from "react";
import Link from "next/link";
import { date, number, plural } from "@shared/lib/format";
import { dayHeading, groupByDay } from "@shared/lib/days";
import {
  mergeDocumentRows,
  type ProcurementOccurrence,
} from "@shared/lib/procurement";
import { DayGroup } from "../ledger/ledger";
import ContractPreview from "../previews/contract-preview";
import ScrollResults from "../scroll-results";
import {
  queryOffset,
  usePagedResults,
} from "@shared/components/use-paged-results";
import { useUrlFilters } from "@shared/components/use-url-filters";
import { useMarkedRow } from "../workbench/marked-row";
import PaneHeader from "../workbench/pane-header";
import { PaneEmpty, PaneNote } from "../workbench/pane-parts";
import PaneSearch from "../workbench/pane-search";
import { RailActions, RailChoice, RailContext } from "../workbench/rail";
import { ProcurementSections } from "../workbench/section-links";
import Workbench from "../workbench/workbench";
import ContractRow from "./contract-row";

type ContractResults = {
  items: ProcurementOccurrence[];
  total: number;
  limit: number;
  offset: number;
  /** Null when the text was too short to search. */
  snapshot_at: string | null;
  source_url: string;
  coverage_note: string;
};
const roles = [
  { value: "all", label: "Abas puses" },
  { value: "buyer", label: "Pasūtītājs" },
  { value: "supplier", label: "Piegādātājs" },
];
const MAX_OFFSET = 100000;

type ContractFilters = ReturnType<typeof parseFilters>;

/** The API answers shorter text with an empty page: it would match almost every contract. */
const MIN_QUERY_LENGTH = 3;

function isTooShort(q: string) {
  const length = q.trim().length;
  return length > 0 && length < MIN_QUERY_LENGTH;
}

function parseFilters(query: string) {
  const params = new URLSearchParams(query);
  const role = params.get("role") || "all";
  const company = params.get("company") || "";
  return {
    q: (params.get("q") || "").slice(0, 200),
    role: roles.some((option) => option.value === role) ? role : "all",
    company: /^[0-9]{11}$/.test(company) ? company : "",
    offset: queryOffset(query, MAX_OFFSET),
  };
}
function serializeFilters(values: ContractFilters) {
  const params = new URLSearchParams();
  if (values.q.trim()) params.set("q", values.q.trim());
  if (values.company) params.set("company", values.company);
  if (values.role !== "all") params.set("role", values.role);
  if (values.offset) params.set("offset", String(values.offset));
  return params.toString();
}

const noFilters: ContractFilters = {
  q: "",
  role: "all",
  company: "",
  offset: 0,
};

/** /procurement: published contract documents, latest first. */
export default function Contracts() {
  const { selection, q, pending, edit, apply, reset } = useUrlFilters({
    path: "/procurement",
    parse: parseFilters,
    // Changing any filter starts the results from the first record again.
    serialize: (values) => serializeFilters({ ...values, offset: 0 }),
  });
  const { role, company } = selection;
  const selectionQuery = serializeFilters(selection);
  const paged = usePagedResults<ContractResults>({
    endpoint: "/api/v1/procurement",
    query: selectionQuery,
    startOffset: selection.offset,
    maxOffset: MAX_OFFSET,
    errorMessage: "Iepirkumu dati šobrīd nav pieejami.",
  });
  const { data, busy, error, stale, capped } = paged;
  const loadMore = useCallback(() => {
    if (!pending) paged.loadMore();
  }, [pending, paged.loadMore]);
  const rows = data && !stale ? mergeDocumentRows(data.items) : [];
  const { marked, rowProps } = useMarkedRow(rows.length, selectionQuery);
  const companyName = data?.items.find(
    (item) => item.company.registration_number === company,
  )?.company.name;
  const clear =
    q || company || role !== "all" ? () => reset(noFilters) : undefined;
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
              <Link href={`/company/${company}`}>{companyName || company}</Link>
            </RailContext>
          )}
          <RailChoice
            title={company ? "Uzņēmuma loma" : "Atrasts kā"}
            value={role}
            onChange={(value) => apply({ role: value })}
            options={roles}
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
        hasMore={!pending && paged.hasMore}
        loading={busy}
        error={error}
        onLoadMore={loadMore}
        resetKey={selectionQuery}
      >
        {data && !stale && !rows.length && (
          <PaneEmpty title="Ieraksti nav atrasti">
            {isTooShort(selection.q)
              ? `Ievadi vismaz ${MIN_QUERY_LENGTH} rakstzīmes.`
              : "Mēģini citu nosaukumu vai uzņēmuma lomu."}
          </PaneEmpty>
        )}
        {selection.offset > 0 && rows.length > 0 && (
          <PaneNote>
            Rezultāti sākot no {number(selection.offset + 1)}. ieraksta.
          </PaneNote>
        )}
        {groupByDay(rows, (item) => item.published_on).map((group, index) => (
          <DayGroup
            key={`${group.day}-${index}`}
            heading={
              group.day
                ? dayHeading(group.day)
                : "Publicēšanas datums nav norādīts"
            }
            aside={group.day ? "publicēts" : null}
          >
            {group.items.map((item) => (
              <ContractRow
                item={item}
                key={item.id}
                rowProps={rowProps(rows.indexOf(item))}
              />
            ))}
          </DayGroup>
        ))}
        {capped && (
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
      <p>
        {data?.coverage_note ||
          "Šis katalogs rāda importētos līgumu dokumentus, nevis atvērtus iepirkuma konkursus."}{" "}
        EIS publicē ierakstu katrai darījuma pusei; ja abas puses ir UR kopijā,
        blakus esošie ieraksti par vienu dokumentu parādīti vienā rindā.
      </p>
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
