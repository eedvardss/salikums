"use client";
import { useState, useEffect } from "react";
import Link from "next/link";
import { ArrowLeft, ArrowUpRight } from "lucide-react";
import type { FundingDetail } from "@/lib/funding";
import { fundingRoles } from "@/lib/funding";
import { money, date, number } from "@/lib/format";
export default function FundingProject({
  initial,
}: {
  initial: FundingDetail;
}) {
  const [tab, setTab] = useState<"payments" | "contracts">(
      initial.payments.total ? "payments" : "contracts",
    ),
    [offset, setOffset] = useState(0),
    [data, setData] = useState(initial),
    [loading, setLoading] = useState(false),
    [error, setError] = useState(""),
    [retry, setRetry] = useState(0);
  useEffect(() => {
    if (!offset) {
      setData(initial);
      setError("");
      setLoading(false);
      return;
    }
    const a = new AbortController();
    setLoading(true);
    setError("");
    fetch(`/api/v1/funding/${initial.id}?offset=${offset}`, {
      signal: a.signal,
    })
      .then(async (r) => {
        if (!r.ok) throw Error("Neizdevās ielādēt ierakstus.");
        return r.json();
      })
      .then((d) => {
        if (!a.signal.aborted) setData(d);
      })
      .catch((e) => {
        if (!a.signal.aborted) setError(e.message);
      })
      .finally(() => {
        if (!a.signal.aborted) setLoading(false);
      });
    return () => a.abort();
  }, [initial, offset, retry]);
  const records = data[tab];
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
          onClick={() => {
            setTab("payments");
            setOffset(0);
          }}
        >
          Maksājumi
          {initial.payment_count ? ` · ${number(initial.payment_count)}` : ""}
        </button>
        <button
          aria-pressed={tab === "contracts"}
          onClick={() => {
            setTab("contracts");
            setOffset(0);
          }}
        >
          Līgumi
          {initial.contracts.total
            ? ` · ${number(initial.contracts.total)}`
            : ""}
        </button>
      </div>
      <div className="project-records" aria-busy={loading}>
        {error ? (
          <p role="alert">
            {error}{" "}
            <button
              className="text-button"
              onClick={() => setRetry((v) => v + 1)}
            >
              Mēģināt vēlreiz
            </button>
          </p>
        ) : !records.total ? (
          <p className="browse-empty">
            Šajā avota kopijā {tab === "payments" ? "maksājumu" : "līgumu"} nav.
          </p>
        ) : tab === "payments" ? (
          <>
            <p className="funding-context-note">
              Maksājumi reģistrēti projektam; tie nenorāda katra partnera vai
              izpildītāja saņemto summu.
            </p>
            <table className="funding-payments">
              <thead>
                <tr>
                  <th>Datums</th>
                  <th>Summa, EUR</th>
                </tr>
              </thead>
              <tbody>
                {data.payments.items.map((p, i) => (
                  <tr key={offset + i}>
                    <td>{date(p.date)}</td>
                    <td>{money(p.amount, "EUR")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        ) : (
          <>
            <p className="funding-context-note">
              Līgumu summas norādītas bez PVN un nav faktiskie maksājumi.
            </p>
            <ul className="project-contracts">
              {data.contracts.items.map((c, i) => (
                <li key={offset + i}>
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
          </>
        )}
        {records.total > data.limit && (
          <div className="browse-pagination">
            <button
              disabled={!offset || loading}
              onClick={() => setOffset((o) => Math.max(0, o - data.limit))}
            >
              Iepriekšējie
            </button>
            <span>
              {offset + 1}–{Math.min(offset + data.limit, records.total)} /{" "}
              {number(records.total)}
            </span>
            <button
              disabled={offset + data.limit >= records.total || loading}
              onClick={() => setOffset((o) => o + data.limit)}
            >
              Nākamie
            </button>
          </div>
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
