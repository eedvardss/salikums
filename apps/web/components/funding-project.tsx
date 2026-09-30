"use client";
import { useState, useEffect } from "react";
import Link from "next/link";
import { ArrowLeft, ArrowUpRight } from "lucide-react";
import type { FundingDetail } from "@/lib/funding";
import { money, date, number } from "@/lib/format";
import ScrollResults from "./scroll-results";

type RecordsTab = "payments" | "contracts";
type PageRequest = { projectId: string; tab: RecordsTab; offset: number };
const maximumOffset = 10_000;
export default function FundingProject({
  initial,
}: {
  initial: FundingDetail;
}) {
  const [tab, setTab] = useState<RecordsTab>(
      initial.payments.total ? "payments" : "contracts",
    ),
    [data, setData] = useState(initial),
    [loading, setLoading] = useState(false),
    [error, setError] = useState(""),
    [retry, setRetry] = useState(0),
    [request, setRequest] = useState<PageRequest | null>(null);
  useEffect(() => {
    setData(initial);
    setTab(initial.payments.total ? "payments" : "contracts");
    setRequest(null);
    setError("");
    setLoading(false);
  }, [initial]);
  useEffect(() => {
    if (!request || request.projectId !== initial.id) return;
    const a = new AbortController();
    setLoading(true);
    setError("");
    fetch(`/api/v1/funding/${initial.id}?offset=${request.offset}`, {
      signal: a.signal,
    })
      .then(async (r) => {
        if (!r.ok) throw Error("Neizdevās ielādēt ierakstus.");
        return r.json();
      })
      .then((page: FundingDetail) => {
        if (a.signal.aborted) return;
        if (!page[request.tab].items.length) {
          throw Error("Nākamie ieraksti šajā avota kopijā nav pieejami.");
        }
        setData((previous) =>
          request.tab === "payments"
            ? {
                ...previous,
                payments: {
                  ...page.payments,
                  items: [...previous.payments.items, ...page.payments.items],
                },
              }
            : {
                ...previous,
                contracts: {
                  ...page.contracts,
                  items: [...previous.contracts.items, ...page.contracts.items],
                },
              },
        );
      })
      .catch((e) => {
        if (!a.signal.aborted) setError(e.message);
      })
      .finally(() => {
        if (!a.signal.aborted) setLoading(false);
      });
    return () => a.abort();
  }, [initial.id, request, retry]);
  const records = data[tab];
  const hasMore =
    records.items.length < records.total &&
    records.items.length <= maximumOffset;
  const switchTab = (next: RecordsTab) => {
    if (next === tab) return;
    setTab(next);
    setRequest(null);
    setLoading(false);
    setError("");
  };
  const loadMore = () => {
    if (loading || !hasMore) return;
    setLoading(true);
    if (error && request?.tab === tab) {
      setRetry((value) => value + 1);
      return;
    }
    setRequest({ projectId: initial.id, tab, offset: records.items.length });
  };
  return (
    <main id="main" className="browse-page funding-detail">
      <Link href="/funding" className="browse-back">
        <ArrowLeft size={15} />
        Finansējums
      </Link>
      <p className="funding-detail-kicker">
        {initial.program_label}
        {initial.status ? ` · ${initial.status}` : ""}
      </p>
      <h1>{initial.name}</h1>
      {initial.recipient && (
        <Link
          className="funding-recipient"
          href={`/company/${initial.recipient.registration_number}`}
        >
          {initial.recipient.name}
          <ArrowUpRight size={16} />
        </Link>
      )}
      <div className="funding-measures">
        <div>
          <span>ES līdzfinansējums</span>
          <strong>{money(initial.eu_funding, "EUR")}</strong>
        </div>
        <div>
          <span>Kopējās izmaksas</span>
          <strong>{money(initial.total_cost, "EUR")}</strong>
        </div>
        <div>
          <span>Projekta maksājumi</span>
          <strong>{money(initial.payments_total, "EUR")}</strong>
        </div>
      </div>
      <div className="funding-dates">
        <span>{initial.number}</span>
        {(initial.start || initial.end) && (
          <span>
            {date(initial.start)}–{date(initial.end)}
          </span>
        )}
      </div>
      {initial.description && (
        <details className="project-description">
          <summary>Par projektu</summary>
          <p>{initial.description}</p>
        </details>
      )}
      {initial.participants.some((p) => p.role === "partner") && (
        <details className="project-description">
          <summary>Projekta partneri</summary>
          <ul>
            {initial.participants
              .filter((p) => p.role === "partner")
              .map((p) => (
                <li key={p.registration_number}>
                  <Link href={`/company/${p.registration_number}`}>
                    {p.name}
                    <ArrowUpRight size={14} />
                  </Link>
                </li>
              ))}
          </ul>
        </details>
      )}
      <div
        className="comparison-view"
        role="group"
        aria-label="Projekta ieraksti"
      >
        <button
          aria-pressed={tab === "payments"}
          onClick={() => switchTab("payments")}
        >
          Maksājumi
          {initial.payment_count ? ` · ${number(initial.payment_count)}` : ""}
        </button>
        <button
          aria-pressed={tab === "contracts"}
          onClick={() => switchTab("contracts")}
        >
          Līgumi
          {initial.contracts.total
            ? ` · ${number(initial.contracts.total)}`
            : ""}
        </button>
      </div>
      <div className="project-records" aria-busy={loading}>
        {!records.total ? (
          <p className="browse-empty">
            Šajā avota kopijā {tab === "payments" ? "maksājumu" : "līgumu"} nav.
          </p>
        ) : tab === "payments" ? (
          <>
            <p className="funding-context-note">
              Maksājumi reģistrēti projektam; tie nenorāda katra partnera vai
              izpildītāja saņemto summu.
            </p>
            <ScrollResults
              label="Projekta maksājumi"
              hasMore={hasMore}
              loading={loading}
              error={error}
              onLoadMore={loadMore}
              resetKey={`${initial.id}:${tab}`}
            >
              <table className="funding-payments">
                <thead>
                  <tr>
                    <th>Datums</th>
                    <th>Summa, EUR</th>
                  </tr>
                </thead>
                <tbody>
                  {data.payments.items.map((p, i) => (
                    <tr key={i}>
                      <td>{date(p.date)}</td>
                      <td>{money(p.amount, "EUR")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </ScrollResults>
          </>
        ) : (
          <>
            <p className="funding-context-note">
              Līgumu summas norādītas bez PVN un nav faktiskie maksājumi.
            </p>
            <ScrollResults
              label="Projekta iepirkumu līgumi"
              hasMore={hasMore}
              loading={loading}
              error={error}
              onLoadMore={loadMore}
              resetKey={`${initial.id}:${tab}`}
            >
              <ul className="project-contracts">
                {data.contracts.items.map((c, i) => (
                  <li key={i}>
                    <div>
                      <h2>{c.reference || "Iepirkuma līgums"}</h2>
                      {c.contractor ? (
                        <Link
                          href={`/company/${c.contractor.registration_number}`}
                        >
                          {c.contractor.name}
                          <ArrowUpRight size={14} />
                        </Link>
                      ) : (
                        <span>
                          Izpildītājs nav sasaistīts ar uzņēmumu reģistru
                        </span>
                      )}
                      <p>
                        {date(c.date)}
                        {c.procedure ? ` · ${c.procedure}` : ""}
                      </p>
                    </div>
                    <div className="contract-amount">
                      <strong>{money(c.amount, "EUR")}</strong>
                      {c.amount_scope === "project_share" && (
                        <small>Uz projektu attiecināmā summa</small>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            </ScrollResults>
          </>
        )}
        {records.items.length > maximumOffset &&
          records.items.length < records.total && (
            <p className="funding-context-note">
              Parādīti {number(records.items.length)} no {number(records.total)}{" "}
              ierakstiem. Pārējie ieraksti pieejami{" "}
              <a href={initial.source_url} target="_blank" rel="noreferrer">
                datu avotā
              </a>
              .
            </p>
          )}
      </div>
      <details className="browse-method">
        <summary>Datu avoti</summary>
        <p>
          <a href={initial.source_url} target="_blank" rel="noreferrer">
            CFLA atvērtie dati ↗
          </a>{" "}
          · EUR
        </p>
        <p>
          {initial.updated_at
            ? `Avotā atjaunots: ${date(initial.updated_at)}. `
            : ""}
          Vietējā kopija: {date(initial.snapshot_at)}.
        </p>
        {initial.source_updated_at && !initial.updated_at && (
          <p>
            Avotā norādītais atjaunošanas datums (
            {date(initial.source_updated_at)}) ir vēlāks par datu kopiju; tas
            nav izmantots aktualitātes noteikšanai.
          </p>
        )}
        <p>
          Saņēmēji, partneri un izpildītāji sasaistīti pēc avota reģistrācijas
          numura. Summas attiecas uz projektu, nevis katru iesaistīto uzņēmumu.
          Līgumu ieraksti netiek summēti ar projekta maksājumiem.
        </p>
      </details>
    </main>
  );
}
