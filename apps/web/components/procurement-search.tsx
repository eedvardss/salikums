"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Search } from "lucide-react";
import Select from "./select";
import ScrollResults from "./scroll-results";
import { date, money, number } from "@/lib/format";

type Company = { registration_number: string; name: string };
type Occurrence = {
  id: string;
  role: "buyer" | "supplier";
  company: Company;
  buyer: Company | null;
  supplier: Company | null;
  title: string | null;
  procurement_identifier: string | null;
  procurement_id: string | null;
  lot_number: string | null;
  lot_title: string | null;
  document_id: string | null;
  related_document_id: string | null;
  document_kind: string | null;
  signed_on: string | null;
  published_on: string | null;
  starts_on: string | null;
  ends_on: string | null;
  amount: number | null;
  currency: string | null;
  initial_amount: number | null;
  initial_currency: string | null;
  source_id: string;
  source_file: string | null;
  source_url: string;
  iub_url: string | null;
};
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
  const offset = Number(params.get("offset") || 0);
  return {
    q: (params.get("q") || "").slice(0, 200),
    role: roles.some((r) => r.value === role) ? role : "all",
    company: /^[0-9]{11}$/.test(company) ? company : "",
    offset: Number.isInteger(offset)
      ? Math.max(0, Math.min(MAX_OFFSET, offset))
      : 0,
  };
}
function searchQuery(values: ReturnType<typeof parse>) {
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
  const params = useSearchParams();
  const query = params.toString();
  const initial = parse(query);
  const selectionQuery = searchQuery(initial);
  const [q, setQ] = useState(initial.q);
  const { role, company } = initial;
  const [data, setData] = useState<Results | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [sources, setSources] = useState(false);
  const [resolvedQuery, setResolvedQuery] = useState<string | null>(null);
  const [more, setMore] = useState(false);
  const [capped, setCapped] = useState(false);
  const writtenQuery = useRef(query);
  const draftQ = useRef(q);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const request = useRef<AbortController | null>(null);
  const inFlight = useRef(false);
  useEffect(() => {
    if (query === writtenQuery.current) return;
    if (timer.current) clearTimeout(timer.current);
    writtenQuery.current = query;
    const next = parse(query);
    draftQ.current = next.q;
    setQ(next.q);
  }, [query]);
  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );
  const loadPage = useCallback(
    async (offset: number, append: boolean) => {
      if (inFlight.current) return;
      const abort = new AbortController();
      request.current = abort;
      inFlight.current = true;
      setBusy(true);
      setError("");
      const pageQuery = new URLSearchParams(selectionQuery);
      pageQuery.set("limit", "20");
      pageQuery.set("offset", String(offset));
      try {
        const response = await fetch("/api/v1/procurement?" + pageQuery, {
          signal: abort.signal,
        });
        if (!response.ok)
          throw new Error("Iepirkumu dati šobrīd nav pieejami.");
        const page: Results = await response.json();
        if (abort.signal.aborted || request.current !== abort) return;
        if (append && !page.items.length && offset < page.total)
          throw new Error("Iepirkumu dati šobrīd nav pieejami.");
        setData((previous) => {
          const items = append && previous ? [...previous.items] : [];
          const seen = new Set(items.map((item) => item.id));
          for (const item of page.items) {
            if (!seen.has(item.id)) {
              items.push(item);
              seen.add(item.id);
            }
          }
          return { ...page, items };
        });
        const next = page.offset + page.limit;
        const remaining = page.items.length > 0 && next < page.total;
        setMore(remaining && next <= MAX_OFFSET);
        setCapped(remaining && next > MAX_OFFSET);
        setResolvedQuery(selectionQuery);
      } catch {
        if (!abort.signal.aborted && request.current === abort)
          setError("Iepirkumu dati šobrīd nav pieejami.");
      } finally {
        if (!abort.signal.aborted && request.current === abort) {
          inFlight.current = false;
          setBusy(false);
        }
      }
    },
    [selectionQuery],
  );
  useEffect(() => {
    setResolvedQuery(null);
    setMore(false);
    setCapped(false);
    void loadPage(parse(selectionQuery).offset, false);
    return () => {
      request.current?.abort();
      inFlight.current = false;
    };
  }, [selectionQuery, loadPage]);
  const selectedCompany = data?.items.find(
    (item) => item.company.registration_number === company,
  )?.company;
  function apply(values = { q: draftQ.current, role, company, offset: 0 }) {
    if (timer.current) clearTimeout(timer.current);
    const next = searchQuery({ ...values, offset: 0 });
    if (next === new URLSearchParams(window.location.search).toString()) return;
    writtenQuery.current = next;
    window.history.replaceState(
      null,
      "",
      "/procurement" + (next ? "?" + next : ""),
    );
  }
  function clear() {
    draftQ.current = "";
    setQ("");
    apply({ q: "", role: "all", company: "", offset: 0 });
  }
  const stale = resolvedQuery !== selectionQuery;
  const pending = q.trim() !== initial.q.trim();
  const hasMore = !stale && !pending && more;
  const loadMore = useCallback(() => {
    if (inFlight.current || pending) return;
    if (error || hasMore) {
      const append = !stale && !!data;
      void loadPage(append ? data.offset + data.limit : initial.offset, append);
    }
  }, [pending, error, hasMore, loadPage, data, initial.offset, stale]);
  return (
    <main id="main" className="browse-page procurement-page">
      <div className="browse-heading">
        <h1>Iepirkumi</h1>
        <span className="procurement-caption">
          Importētie EIS līgumu dokumenti
        </span>
      </div>
      <div className="procurement-controls" role="search">
        <div className="discovery-search">
          <Search size={19} />
          <input
            aria-label="Meklēt iepirkumu vai uzņēmumu"
            placeholder="Iepirkums, uzņēmums vai reģistrācijas numurs"
            value={q}
            maxLength={200}
            onChange={(event) => {
              const value = event.target.value;
              draftQ.current = value;
              setQ(value);
              if (timer.current) clearTimeout(timer.current);
              timer.current = setTimeout(() => apply(), 350);
            }}
          />
        </div>
        <Select
          label="Uzņēmuma loma iepirkumā"
          value={role}
          options={roles}
          onValueChange={(value) => {
            apply({ q: draftQ.current, role: value, company, offset: 0 });
          }}
        />
      </div>
      {company && (
        <p className="procurement-company-filter">
          <Link href={`/company/${company}`}>
            {selectedCompany?.name || company}
          </Link>
          <button
            className="quiet-toggle"
            onClick={() => {
              apply({ q: draftQ.current, role, company: "", offset: 0 });
            }}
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
          <button className="quiet-toggle" onClick={clear}>
            Notīrīt
          </button>
        )}
      </div>
      <ScrollResults
        label="Iepirkumu meklēšanas rezultāti"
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
                  {initial.offset > 0 && (
                    <p className="funding-context-note">
                      Rezultāti sākot no {number(initial.offset + 1)}. ieraksta.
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
            <Link href="/sources">Visi datu avoti</Link>
          </div>
        )}
      </div>
    </main>
  );
}
