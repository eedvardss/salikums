"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ArrowLeft, ArrowRight, Search } from "lucide-react";
import Select from "./select";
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
      ? Math.max(0, Math.min(100000, offset))
      : 0,
  };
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
  const [q, setQ] = useState(initial.q);
  const [role, setRole] = useState(initial.role);
  const [company, setCompany] = useState(initial.company);
  const [offset, setOffset] = useState(initial.offset);
  const [data, setData] = useState<Results | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [sources, setSources] = useState(false);
  const writtenQuery = useRef(query);
  const pending = useRef<{ abort: AbortController; timer: number } | null>(
    null,
  );
  useEffect(() => {
    if (query === writtenQuery.current) return;
    if (pending.current) {
      pending.current.abort.abort();
      window.clearTimeout(pending.current.timer);
    }
    writtenQuery.current = query;
    const next = parse(query);
    setQ(next.q);
    setRole(next.role);
    setCompany(next.company);
    setOffset(next.offset);
  }, [query]);
  useEffect(() => {
    const abort = new AbortController();
    setBusy(true);
    setError("");
    const timer = window.setTimeout(
      () => {
        const p = new URLSearchParams();
        if (q.trim()) p.set("q", q.trim());
        if (company) p.set("company", company);
        if (role !== "all") p.set("role", role);
        if (offset) p.set("offset", String(offset));
        writtenQuery.current = p.toString();
        window.history.replaceState(
          null,
          "",
          "/procurement" + (p.size ? "?" + p.toString() : ""),
        );
        p.set("limit", "20");
        fetch("/api/v1/procurement?" + p.toString(), { signal: abort.signal })
          .then(async (response) => {
            if (!response.ok)
              throw new Error("Iepirkumu dati šobrīd nav pieejami.");
            return response.json() as Promise<Results>;
          })
          .then((result) => {
            if (!abort.signal.aborted) setData(result);
          })
          .catch(() => {
            if (!abort.signal.aborted)
              setError("Iepirkumu dati šobrīd nav pieejami.");
          })
          .finally(() => {
            if (!abort.signal.aborted) setBusy(false);
          });
      },
      q.trim() === (new URLSearchParams(writtenQuery.current).get("q") || "")
        ? 0
        : 350,
    );
    pending.current = { abort, timer };
    return () => {
      window.clearTimeout(timer);
      abort.abort();
      if (pending.current?.abort === abort) pending.current = null;
    };
  }, [q, role, company, offset, attempt]);
  const selectedCompany = data?.items.find(
    (item) => item.company.registration_number === company,
  )?.company;
  function clear() {
    setQ("");
    setRole("all");
    setCompany("");
    setOffset(0);
  }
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
              setQ(event.target.value);
              setOffset(0);
            }}
          />
        </div>
        <Select
          label="Uzņēmuma loma iepirkumā"
          value={role}
          options={roles}
          onValueChange={(value) => {
            setRole(value);
            setOffset(0);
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
              setCompany("");
              setOffset(0);
            }}
          >
            Visi uzņēmumi
          </button>
        </p>
      )}
      <div className="browse-results-toolbar">
        <p role="status">
          {busy
            ? "Meklē ierakstus…"
            : data
              ? `${number(data.total)} dokumentu un lomu ieraksti`
              : ""}
        </p>
        {(q || company || role !== "all") && (
          <button className="quiet-toggle" onClick={clear}>
            Notīrīt
          </button>
        )}
      </div>
      {error ? (
        <div role="alert" className="browse-empty">
          <p>{error}</p>
          <button
            className="quiet-toggle"
            onClick={() => setAttempt((value) => value + 1)}
          >
            Mēģināt vēlreiz
          </button>
        </div>
      ) : (
        data && (
          <div aria-busy={busy} className={busy ? "loading-results" : ""}>
            {!data.items.length ? (
              <div className="browse-empty">
                <h2>Ieraksti nav atrasti</h2>
                <p>Mēģini citu nosaukumu vai uzņēmuma lomu.</p>
              </div>
            ) : (
              <>
                <ul className="procurement-list">
                  {data.items.map((item) => (
                    <ContractRow item={item} key={item.id} />
                  ))}
                </ul>
                <div className="browse-pagination">
                  <button
                    disabled={!data.offset || busy}
                    onClick={() =>
                      setOffset(Math.max(0, data.offset - data.limit))
                    }
                  >
                    <ArrowLeft size={16} /> Iepriekšējie
                  </button>
                  <span>
                    {number(data.offset + 1)}–
                    {number(data.offset + data.items.length)} /{" "}
                    {number(data.total)}
                  </span>
                  <button
                    disabled={
                      data.offset + data.items.length >= data.total ||
                      data.offset >= 100000 ||
                      busy
                    }
                    onClick={() =>
                      setOffset(Math.min(100000, data.offset + data.limit))
                    }
                  >
                    Nākamie <ArrowRight size={16} />
                  </button>
                </div>
              </>
            )}
          </div>
        )
      )}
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
