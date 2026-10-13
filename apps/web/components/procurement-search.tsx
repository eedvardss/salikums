"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { ArrowRight, ArrowUpRight } from "lucide-react";
import { date, money, number, plural } from "@/lib/format";
import { dayHeading, groupByDay } from "@/lib/days";
import {
  contractParties,
  mergeDocumentRows,
  type ProcurementCompany,
  type ProcurementOccurrence as Occurrence,
} from "@/lib/procurement";
import ledger from "./ledger.module.css";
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
import { queryOffset, usePagedResults } from "./use-paged-results";
import { useUrlFilters } from "./use-url-filters";

type Results = {
  items: Occurrence[];
  total: number;
  limit: number;
  offset: number;
  snapshot_at: string;
  source_url: string;
  coverage_note: string;
};
const roles = [
  { value: "all", label: "Visas lomas" },
  { value: "buyer", label: "Pasūtītājs" },
  { value: "supplier", label: "Piegādātājs" },
];
const MAX_OFFSET = 100000;

function parse(query: string) {
  const params = new URLSearchParams(query);
  const role = params.get("role") || "all";
  const company = params.get("company") || "";
  return {
    q: (params.get("q") || "").slice(0, 200),
    role: roles.some((r) => r.value === role) ? role : "all",
    company: /^[0-9]{11}$/.test(company) ? company : "",
    offset: queryOffset(query, MAX_OFFSET),
  };
}
function serialize(values: ReturnType<typeof parse>) {
  const params = new URLSearchParams();
  if (values.q.trim()) params.set("q", values.q.trim());
  if (values.company) params.set("company", values.company);
  if (values.role !== "all") params.set("role", values.role);
  if (values.offset) params.set("offset", String(values.offset));
  return params.toString();
}

function Party({ company }: { company: ProcurementCompany | null }) {
  return company ? (
    <Link href={`/company/${company.registration_number}`}>{company.name}</Link>
  ) : (
    <span className={ledger.quiet}>nav UR kopijā</span>
  );
}

function ContractRow({ item }: { item: Occurrence }) {
  const [expanded, setExpanded] = useState(false);
  const { buyer, supplier } = contractParties(item);
  const facts = [
    ["Dokuments", item.document_kind],
    ["Dokumenta ID", item.document_id],
    ["Saistītais dokuments", item.related_document_id],
    ["Iepirkuma ID", item.procurement_id],
    ["Daļa", [item.lot_number, item.lot_title].filter(Boolean).join(" · ")],
    ["Parakstīts", item.signed_on ? date(item.signed_on) : null],
    [
      "Izpildes periods",
      [item.starts_on, item.ends_on]
        .filter(Boolean)
        .map((d) => date(d))
        .join(" – "),
    ],
    [
      "Sākotnējā summa",
      item.initial_amount != null && item.initial_currency
        ? money(item.initial_amount, item.initial_currency)
        : null,
    ],
    ["Avota fails", item.source_file],
    ["Avota ieraksts", item.source_id],
  ].filter(([, value]) => value);
  return (
    <li className={`${ledger.row} ${ledger.noWhen}`}>
      <div className={ledger.what}>
        <a
          href={item.source_url}
          target="_blank"
          rel="noreferrer"
          className={ledger.title}
        >
          {item.title || "Iepirkuma dokuments"}
          <ArrowUpRight size={13} aria-label="(atveras EIS)" />
        </a>
        <div className={ledger.meta}>
          <span>
            <span className={ledger.quiet}>Pasūtītājs </span>
            <Party company={buyer} />
          </span>
          <span>
            <span className={ledger.quiet}>Piegādātājs </span>
            <Party company={supplier} />
          </span>
        </div>
        <div className={ledger.meta}>
          {item.document_kind && (
            <span className={ledger.quiet}>{item.document_kind}</span>
          )}
          {item.procurement_identifier && (
            <span className={ledger.quiet}>{item.procurement_identifier}</span>
          )}
          {item.lot_number && (
            <span className={ledger.quiet}>{item.lot_number}. daļa</span>
          )}
          <span className={ledger.actions}>
            <Link
              href={`/procurement/contracts/${encodeURIComponent(item.history_reference || item.id)}`}
            >
              Dokumentu vēsture
            </Link>
            <button
              type="button"
              aria-expanded={expanded}
              aria-controls={`record-${item.id}`}
              onClick={() => setExpanded((value) => !value)}
            >
              {expanded ? "Aizvērt detaļas" : "Detaļas"}
            </button>
          </span>
        </div>
        {expanded && (
          <div id={`record-${item.id}`} className={ledger.details}>
            <dl>
              {facts.map(([label, value]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
            <div className={ledger.actions}>
              <a href={item.source_url} target="_blank" rel="noreferrer">
                EIS avots <ArrowUpRight size={12} aria-hidden="true" />
              </a>
              {item.iub_url && (
                <a href={item.iub_url} target="_blank" rel="noreferrer">
                  IUB publikācija <ArrowUpRight size={12} aria-hidden="true" />
                </a>
              )}
            </div>
          </div>
        )}
      </div>
      <div
        className={`${ledger.value} ${item.amount == null ? ledger.none : ""}`}
      >
        {item.amount == null ? (
          "Summa nav norādīta"
        ) : (
          <>
            {item.currency
              ? money(item.amount, item.currency)
              : number(item.amount)}
            <small>
              {item.currency ? "aktuālā summa" : "valūta nav norādīta"}
            </small>
          </>
        )}
      </div>
    </li>
  );
}

export default function ProcurementSearch() {
  const { selection, q, pending, edit, apply, reset } = useUrlFilters({
    path: "/procurement",
    parse,
    // Changing any filter starts the results from the first record again.
    serialize: (values) => serialize({ ...values, offset: 0 }),
  });
  const { role, company } = selection;
  const selectionQuery = serialize(selection);
  const paged = usePagedResults<Results>({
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
  const rail = (
    <>
      <RailSearch
        label="Meklēt iepirkumu vai uzņēmumu"
        placeholder="Iepirkums, uzņēmums, numurs"
        value={q}
        onChange={edit}
      />
      {company && (
        <RailContext
          title="Uzņēmums"
          clearLabel="Visi uzņēmumi"
          onClear={() => apply({ company: "" })}
        >
          <Link href={`/company/${company}`}>
            {selectedCompany?.name || company}
          </Link>
        </RailContext>
      )}
      <Facet
        title={company ? "Uzņēmuma loma" : "Atrasts kā"}
        value={role}
        onChange={(value) => apply({ role: value })}
        options={roles.map((r) => ({
          value: r.value,
          label: r.value === "all" ? "Abas puses" : r.label,
        }))}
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
  return (
    <main id="main" className={`browse-page ${s.shell}`}>
      <ProcurementHeader view="contracts" />
      <SectionLayout rail={rail}>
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
                  Ieraksti nav atrasti. Mēģini citu nosaukumu vai uzņēmuma lomu.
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
        <details className={s.sources}>
          <summary>Par datiem un avotiem</summary>
          <p>
            {data?.coverage_note ||
              "Šis katalogs rāda importētos līgumu dokumentus, nevis atvērtus iepirkuma konkursus."}{" "}
            EIS publicē ierakstu katrai darījuma pusei; ja abas puses ir UR
            kopijā, blakus esošie ieraksti par vienu dokumentu parādīti vienā
            rindā.
          </p>
          {data && (
            <p>
              Vietējās kopijas datums: {date(data.snapshot_at)}.{" "}
              <a href={data.source_url} target="_blank" rel="noreferrer">
                IUB / EIS atvērtie dati
              </a>{" "}
              · <Link href="/sources">Visi datu avoti</Link>
            </p>
          )}
        </details>
      </SectionLayout>
    </main>
  );
}
