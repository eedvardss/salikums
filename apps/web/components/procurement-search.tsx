"use client";

import Link from "next/link";
import ProcurementHeader from "./procurement-header";
import { useCallback, useState } from "react";
import { Search } from "lucide-react";
import Select from "./select";
import ScrollResults from "./scroll-results";
import { date, money, number } from "@/lib/format";
import type { ProcurementOccurrence as Occurrence } from "@/lib/procurement";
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

function ContractRow({ item }: { item: Occurrence }) {
  const [expanded, setExpanded] = useState(false);
  const counterpart = item.role === "buyer" ? item.supplier : item.buyer;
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
    <li className="procurement-row">
      <div className="procurement-row-main">
        <a
          href={item.source_url}
          target="_blank"
          rel="noreferrer"
          className="procurement-title"
        >
          {item.title || "Iepirkuma dokuments"}
        </a>
        <div className="procurement-meta">
          <Link href={`/company/${item.company.registration_number}`}>
            {item.company.name}
          </Link>
          <span>{item.role === "buyer" ? "Pasūtītājs" : "Piegādātājs"}</span>
          {item.procurement_identifier && (
            <span>{item.procurement_identifier}</span>
          )}
        </div>
        <div className="procurement-counterpart">
          <span>
            {item.role === "buyer" ? "Piegādātājs: " : "Pasūtītājs: "}
          </span>
          {counterpart ? (
            <Link href={`/company/${counterpart.registration_number}`}>
              {counterpart.name}
            </Link>
          ) : (
            <span>nav pārbaudīts UR kopijā</span>
          )}
        </div>
      </div>
      <div className="procurement-amount">
        <strong>
          {item.amount == null
            ? "Nav norādīts"
            : item.currency
              ? money(item.amount, item.currency)
              : number(item.amount)}
        </strong>
        <span>
          {item.amount != null && !item.currency
            ? "Valūta nav norādīta"
            : "Dokumenta aktuālā summa"}
        </span>
      </div>
      <div className="procurement-row-end">
        <span>
          {item.published_on ? date(item.published_on) : "Datums nav norādīts"}
        </span>
        <Link
          href={`/procurement/contracts/${encodeURIComponent(item.history_reference || item.id)}`}
          className="quiet-toggle"
        >
          Dokumentu vēsture
        </Link>
        <button
          className="quiet-toggle"
          aria-expanded={expanded}
          aria-controls={`record-${item.id}`}
          onClick={() => setExpanded((value) => !value)}
        >
          {expanded ? "Aizvērt detaļas" : "Detaļas"}
        </button>
      </div>
      {expanded && (
        <div id={`record-${item.id}`} className="procurement-details">
          <dl>
            {facts.map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
          <div className="procurement-source-links">
            <a href={item.source_url} target="_blank" rel="noreferrer">
              EIS avots
            </a>
            {item.iub_url && (
              <a href={item.iub_url} target="_blank" rel="noreferrer">
                IUB publikācija
              </a>
            )}
          </div>
        </div>
      )}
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
  const [sources, setSources] = useState(false);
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
  return (
    <main id="main" className="browse-page procurement-page">
      <ProcurementHeader view="contracts" />
      <div className="browse-controls" role="search">
        <div className="discovery-search">
          <Search size={19} />
          <input
            aria-label="Meklēt iepirkumu vai uzņēmumu"
            placeholder="Iepirkums, uzņēmums vai reģistrācijas numurs"
            value={q}
            maxLength={200}
            onChange={(event) => edit(event.target.value)}
          />
        </div>
        <Select
          label="Uzņēmuma loma iepirkumā"
          value={role}
          options={roles}
          onValueChange={(value) => apply({ role: value })}
        />
      </div>
      {company && (
        <p className="procurement-company-filter">
          <Link href={`/company/${company}`}>
            {selectedCompany?.name || company}
          </Link>
          <button
            className="quiet-toggle"
            onClick={() => apply({ company: "" })}
          >
            Visi uzņēmumi
          </button>
        </p>
      )}
      <div className="browse-results-toolbar">
        <p role="status">
          {stale && busy
            ? "Meklē ierakstus…"
            : !stale && data
              ? `${number(data.total)} dokumentu un lomu ieraksti · ielādēti ${number(data.items.length)}`
              : ""}
        </p>
        {(q || company || role !== "all") && (
          <button
            className="quiet-toggle"
            onClick={() =>
              reset({ q: "", role: "all", company: "", offset: 0 })
            }
          >
            Notīrīt
          </button>
        )}
      </div>
      <ScrollResults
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
          {data && (
            <div>
              {!data.items.length ? (
                <div className="browse-empty">
                  <h2>Ieraksti nav atrasti</h2>
                  <p>Mēģini citu nosaukumu vai uzņēmuma lomu.</p>
                </div>
              ) : (
                <>
                  {selection.offset > 0 && (
                    <p className="funding-context-note">
                      Rezultāti sākot no {number(selection.offset + 1)}.
                      ieraksta.
                    </p>
                  )}
                  <ul className="procurement-list">
                    {data.items.map((item) => (
                      <ContractRow item={item} key={item.id} />
                    ))}
                  </ul>
                </>
              )}
            </div>
          )}
          {capped && (
            <p className="funding-context-note">
              Sasniegts atlases ielādes limits. Sašaurini meklējumu, lai
              apskatītu pārējos ierakstus.
            </p>
          )}
        </div>
      </ScrollResults>
      <p className="procurement-caption">
        Dokumenta summa nav izmaksātais finansējums. Grozījumi un abu darījuma
        pušu lomas var veidot vairākus ierakstus.
      </p>
      <div className="procurement-provenance">
        <button
          className="quiet-toggle"
          aria-expanded={sources}
          aria-controls="procurement-sources"
          onClick={() => setSources((value) => !value)}
        >
          Par datiem un avotiem
        </button>
        {sources && (
          <div id="procurement-sources">
            <p>
              {data?.coverage_note ||
                "Šis katalogs rāda importētos līgumu dokumentus, nevis atvērtus iepirkuma konkursus."}
            </p>
            {data && (
              <p>
                Vietējās kopijas datums: {date(data.snapshot_at)}.{" "}
                <a href={data.source_url} target="_blank" rel="noreferrer">
                  IUB / EIS atvērtie dati
                </a>
              </p>
            )}
            <Link
              href={`/projects/opportunities${company ? `?company=${company}` : ""}`}
            >
              Plānotie iepirkumi (CFLA)
            </Link>{" "}
            · <Link href="/sources">Visi datu avoti</Link>
          </div>
        )}
      </div>
    </main>
  );
}
