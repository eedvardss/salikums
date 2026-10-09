"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { date, number, plural } from "@/lib/format";
import {
  percent,
  type ProcurementActivity,
  type TenderBuyer,
} from "@/lib/procurement";
import TenderRow from "./tender-row";
import styles from "./open-tenders.module.css";

const failure = "Iepirkumu dalības datus neizdevās ielādēt.";
const years = (first?: number | null, last?: number | null) =>
  first && last ? (first === last ? `${first}` : `${first}–${last}`) : "";

function Buyer({ buyer }: { buyer: TenderBuyer }) {
  const name = buyer.name || "Pasūtītājs ārpus UR kopijas";
  return buyer.linked ? (
    <Link href={`/company/${buyer.registration_number}`}>{name}</Link>
  ) : (
    <span>{name}</span>
  );
}

/** Open tenders as buyer, offers received, and EIS bidding with co-bidders. */
export default function CompanyProcurementActivity({
  company,
}: {
  company: string;
}) {
  const [data, setData] = useState<ProcurementActivity | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setError("");
    fetch(`/api/v1/companies/${company}/procurement-activity`, {
      signal: abort.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw new Error(failure);
        return response.json() as Promise<ProcurementActivity>;
      })
      .then((result) => {
        if (!abort.signal.aborted) setData(result);
      })
      .catch(() => {
        if (!abort.signal.aborted) setError(failure);
      });
    return () => abort.abort();
  }, [company, attempt]);

  if (error)
    return (
      <p role="alert" className="empty-inline">
        {error}{" "}
        <button
          className="text-action"
          onClick={() => setAttempt((n) => n + 1)}
        >
          Mēģināt vēlreiz
        </button>
      </p>
    );
  if (!data)
    return (
      <p role="status" className="empty-inline">
        Ielādējam iepirkumu dalību…
      </p>
    );
  if (!data.available) return null;
  const open = data.open_tenders;
  const competition = data.competition;
  const bidding = data.bidding;
  if (!open?.total && !competition && !bidding) return null;
  return (
    <section className={styles.activity} aria-label="Iepirkumu konkurence">
      {open && open.total > 0 && (
        <div className={styles.block}>
          <div className="section-title">
            <h3>Atvērtie konkursi</h3>
            <span>{number(open.total)}</span>
          </div>
          <ul className={styles.list}>
            {open.items.map((item) => (
              <TenderRow key={item.id} item={item} showBuyer={false} />
            ))}
          </ul>
          {open.total > open.items.length && (
            <p className={styles.more}>
              <Link href={`/procurement/tenders?buyer=${company}`}>
                Visi {number(open.total)} atvērtie konkursi →
              </Link>
            </p>
          )}
        </div>
      )}
      {competition && (
        <div className={styles.block}>
          <h3>
            Piedāvājumi pasūtītāja iepirkumos{" "}
            {years(competition.first_year, competition.last_year)}
          </h3>
          <ul className={styles.stats}>
            <li>
              <strong>
                {competition.average_offers != null
                  ? number(competition.average_offers, 1)
                  : "—"}
              </strong>
              vidēji piedāvājumi uz daļu
            </li>
            <li>
              <strong>
                {competition.single_offer_share != null
                  ? percent(competition.single_offer_share)
                  : "—"}
              </strong>
              ar vienu piedāvājumu ({number(competition.single_offer)} no{" "}
              {number(competition.with_offers)})
            </li>
            {competition.no_offers > 0 && (
              <li>
                <strong>{number(competition.no_offers)}</strong>
                {plural(competition.no_offers, "daļa", "daļas")} bez
                piedāvājumiem
              </li>
            )}
          </ul>
          <p className={styles.note}>{data.notes?.competition}</p>
        </div>
      )}
      {bidding && (
        <div className={styles.block}>
          <h3>
            Dalība iepirkumos {years(bidding.first_year, bidding.last_year)}
          </h3>
          <p className={styles.lead}>
            Piedalījās <strong>{number(bidding.procurements)}</strong>{" "}
            {plural(bidding.procurements, "iepirkumā", "iepirkumos")}, uzvarēja{" "}
            <strong>{number(bidding.won_procurements)}</strong>
            <span className={styles.note}>
              {" "}
              · {number(bidding.lots)}{" "}
              {plural(bidding.lots, "piedāvājums", "piedāvājumi")} daļām,{" "}
              {number(bidding.won_lots)} ar līgumu
            </span>
          </p>
          <div className={styles.columns}>
            {bidding.co_bidders.length > 0 && (
              <div>
                <h4>Biežākie konkurenti</h4>
                <ul className={styles.ranked}>
                  {bidding.co_bidders.map((row) => (
                    <li key={row.company.registration_number}>
                      <Link
                        href={`/company/${row.company.registration_number}`}
                      >
                        {row.company.name}
                      </Link>
                      <span>
                        {number(row.shared_procurements)}{" "}
                        {plural(
                          row.shared_procurements,
                          "kopīgs iepirkums",
                          "kopīgi iepirkumi",
                        )}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {bidding.buyers.length > 0 && (
              <div>
                <h4>Pasūtītāji</h4>
                <ul className={styles.ranked}>
                  {bidding.buyers.map((row) => (
                    <li key={row.buyer.registration_number}>
                      <Buyer buyer={row.buyer} />
                      <span>
                        {number(row.procurements)}{" "}
                        {plural(row.procurements, "iepirkums", "iepirkumi")} ·
                        uzvarēti {number(row.won)}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
          <h4 className={styles.lead}>Pēdējās dalības</h4>
          <ul className={styles.recent}>
            {bidding.recent.map((row) => (
              <li key={row.procurement_id}>
                <div>
                  <a href={row.eis_url} target="_blank" rel="noreferrer">
                    {row.title || row.reference || "EIS iepirkums"}{" "}
                    <ArrowUpRight size={11} aria-hidden="true" />
                  </a>
                  <small>
                    {row.buyer && <Buyer buyer={row.buyer} />}
                    {row.opened_on
                      ? ` · atvērts ${date(row.opened_on)}`
                      : row.year
                        ? ` · ${row.year}`
                        : ""}
                    {row.lots > 1
                      ? ` · ${number(row.lots)} ${plural(row.lots, "daļa", "daļas")}`
                      : ""}
                  </small>
                </div>
                <span className={styles.outcome} data-won={row.won_lots > 0}>
                  {row.won_lots > 0
                    ? row.lots > 1
                      ? `Līgums ${number(row.won_lots)} ${plural(row.won_lots, "daļai", "daļām")}`
                      : "Līgums noslēgts"
                    : "Līgums nav publicēts"}
                </span>
              </li>
            ))}
          </ul>
          <p className={styles.note}>{data.notes?.bidding}</p>
        </div>
      )}
      <p className={styles.note}>
        Avoti:{" "}
        {data.sources?.map((source, index) => (
          <span key={source.key}>
            {index > 0 && " · "}
            <a href={source.dataset_url} target="_blank" rel="noreferrer">
              {source.title}
            </a>{" "}
            ({source.licence}, kopija {date(source.acquired_at)})
          </span>
        ))}
      </p>
    </section>
  );
}
