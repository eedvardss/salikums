"use client";

import Link from "next/link";
import { useCallback } from "react";
import { ArrowRight } from "lucide-react";
import { date, number, plural } from "@shared/lib/format";
import { dayHeading, groupByDay } from "@shared/lib/days";
import {
  mergeDocumentRows,
  type ProcurementOccurrence,
} from "@shared/lib/procurement";
import ContractRow from "./contract-row";
import ProcurementHeader from "./procurement-header";
import ScrollResults from "./scroll-results";
import {
  DayGroup,
  Facet,
  RailContext,
  RailLinks,
  RailSearch,
  SectionLayout,
  sectionStyles as s,
} from "./section-ui";
import {
  queryOffset,
  usePagedResults,
} from "@shared/components/use-paged-results";
import { useUrlFilters } from "@shared/components/use-url-filters";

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

/** /procurement: published contract documents, latest first. */
export default function ProcurementSearch() {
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
  const hasMore = !pending && paged.hasMore;
  const loadMore = useCallback(() => {
    if (!pending) paged.loadMore();
  }, [pending, paged.loadMore]);
  const selectedCompany = data?.items.find(
    (item) => item.company.registration_number === company,
  )?.company;
  const filtered = !!q || !!company || role !== "all";
  const rows = data ? mergeDocumentRows(data.items) : [];
  return (
    <main id="main" className={`browse-page ${s.shell}`}>
      <ProcurementHeader view="contracts" />
      <SectionLayout
        rail={
          <ContractsRail
            q={q}
            company={company}
            companyName={selectedCompany?.name}
            role={role}
            onSearch={edit}
            onApply={apply}
          />
        }
      >
        <p className={s.summary} aria-live="polite">
          {data && !stale ? (
            <>
              {number(data.total)}{" "}
              {plural(
                data.total,
                "līguma dokumenta ieraksts",
                "līguma dokumentu ieraksti",
              )}
              . <span>Jaunākie publicētie vispirms.</span>
            </>
          ) : (
            <span>
              {error
                ? "Dati šobrīd nav pieejami."
                : "Ielādē līgumu dokumentus…"}
            </span>
          )}
        </p>
        <p className={s.status} role="status">
          {stale && busy
            ? "Meklē…"
            : "Dokumenta summa nav izmaksātais finansējums; grozījumi ir atsevišķi dokumenti."}
          {filtered && (
            <button
              type="button"
              onClick={() =>
                reset({ q: "", role: "all", company: "", offset: 0 })
              }
            >
              Notīrīt atlasi
            </button>
          )}
        </p>
        <ScrollResults
          flow
          label="Iepirkumu meklēšanas rezultāti"
          initialLoading={!data}
          hasMore={hasMore}
          loading={busy}
          error={error}
          onLoadMore={loadMore}
          resetKey={selectionQuery}
        >
          <div
            style={{ visibility: stale ? "hidden" : undefined }}
            aria-hidden={stale || undefined}
            inert={stale || undefined}
          >
            {data &&
              (!rows.length ? (
                <p className={s.empty}>
                  {isTooShort(selection.q)
                    ? `Ievadi vismaz ${MIN_QUERY_LENGTH} rakstzīmes.`
                    : "Ieraksti nav atrasti. Mēģini citu nosaukumu vai uzņēmuma lomu."}
                </p>
              ) : (
                <>
                  {selection.offset > 0 && (
                    <p className={s.status}>
                      Rezultāti sākot no {number(selection.offset + 1)}.
                      ieraksta.
                    </p>
                  )}
                  {groupByDay(rows, (item) => item.published_on).map(
                    (group, index) => (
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
                          <ContractRow item={item} key={item.id} />
                        ))}
                      </DayGroup>
                    ),
                  )}
                </>
              ))}
            {capped && (
              <p className={s.empty}>
                Sasniegts atlases ielādes limits. Sašaurini meklējumu, lai
                apskatītu pārējos ierakstus.
              </p>
            )}
          </div>
        </ScrollResults>
        <ContractsDataNote data={data} />
      </SectionLayout>
    </main>
  );
}

function ContractsRail({
  q,
  company,
  companyName,
  role,
  onSearch,
  onApply,
}: {
  /** The search text being typed. */
  q: string;
  /** Registration number the documents are narrowed to. */
  company: string;
  companyName?: string;
  role: string;
  onSearch: (text: string) => void;
  onApply: (changes: Partial<ContractFilters>) => void;
}) {
  return (
    <>
      <RailSearch
        label="Meklēt iepirkumu vai uzņēmumu"
        placeholder="Iepirkums, uzņēmums, numurs"
        value={q}
        onChange={onSearch}
      />
      {company && (
        <RailContext
          title="Uzņēmums"
          clearLabel="Visi uzņēmumi"
          onClear={() => onApply({ company: "" })}
        >
          <Link href={`/company/${company}`}>{companyName || company}</Link>
        </RailContext>
      )}
      <Facet
        title={company ? "Uzņēmuma loma" : "Atrasts kā"}
        value={role}
        onChange={(value) => onApply({ role: value })}
        options={roles}
      />
      <RailLinks>
        <Link href="/procurement/tenders">
          Atvērtie konkursi <ArrowRight size={13} aria-hidden="true" />
        </Link>
        <Link
          href={`/projects/opportunities${company ? `?company=${company}` : ""}`}
        >
          Plānotie iepirkumi (CFLA) <ArrowRight size={13} aria-hidden="true" />
        </Link>
      </RailLinks>
    </>
  );
}

function ContractsDataNote({ data }: { data: ContractResults | null }) {
  return (
    <details className={s.sources}>
      <summary>Par datiem un avotiem</summary>
      <p>
        {data?.coverage_note ||
          "Šis katalogs rāda importētos līgumu dokumentus, nevis atvērtus iepirkuma konkursus."}{" "}
        EIS publicē ierakstu katrai darījuma pusei; ja abas puses ir UR kopijā,
        blakus esošie ieraksti par vienu dokumentu parādīti vienā rindā.
      </p>
      {data && (
        <p>
          {data.snapshot_at && (
            <>Vietējās kopijas datums: {date(data.snapshot_at)}. </>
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
