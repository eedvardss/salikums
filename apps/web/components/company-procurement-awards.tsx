"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { date, number, plural } from "@/lib/format";
import {
  awardAmount,
  eurShort,
  type AwardItem,
  type Awards,
  type AwardSummary,
} from "@/lib/procurement-extras";
import open from "./open-tenders.module.css";
import styles from "./procurement-extras.module.css";

const failure = "IUB līgumu paziņojumus neizdevās ielādēt.";
const PAGE = 10;

function Summary({ label, summary }: { label: string; summary: AwardSummary }) {
  return (
    <li>
      <strong>{number(summary.awards)}</strong>
      {label}
      {summary.tender_awards > 0 && summary.tender_sum > 0 && (
        <>
          {" "}
          · {eurShort(summary.tender_sum)}
          {summary.framework_awards > 0 &&
            `, bez ${number(summary.framework_awards)} ietvara ${plural(summary.framework_awards, "līguma", "līgumiem")}`}
        </>
      )}
    </li>
  );
}

function Award({ item }: { item: AwardItem }) {
  const amount = awardAmount(item);
  const other = item.counterparty;
  const link = item.iub_url ?? item.eis_url;
  return (
    <li className={styles.award}>
      <div>
        {link ? (
          <a href={link} target="_blank" rel="noreferrer">
            {item.title} <ArrowUpRight size={11} aria-hidden="true" />
          </a>
        ) : (
          <span>{item.title}</span>
        )}
        <small>
          {item.role === "supplier" ? "Pasūtītājs" : "Uzvarētājs"}
          {": "}
          {other ? (
            other.linked ? (
              <Link href={`/company/${other.registration_number}`}>
                {other.name}
              </Link>
            ) : (
              (other.name ?? "ārpus UR kopijas")
            )
          ) : (
            "ārpus UR kopijas"
          )}
          {item.date ? ` · ${date(item.date)}` : ""}
          {item.lot ? ` · ${item.lot}. daļa` : ""}
          {item.contract_reference ? ` · ${item.contract_reference}` : ""}
        </small>
      </div>
      <div className={styles.figure}>
        <strong>{amount ? amount.text : "—"}</strong>
        <span>{amount ? amount.label : "Summa nav publicēta"}</span>
        <span className={styles.source} title="Avots: IUB paziņojums">
          IUB
        </span>
      </div>
    </li>
  );
}

/** Contract awards from IUB result notices that EIS does not publish, each marked with its source. */
export default function CompanyProcurementAwards({
  company,
}: {
  company: string;
}) {
  const [data, setData] = useState<Awards | null>(null);
  const [items, setItems] = useState<AwardItem[]>([]);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    const abort = new AbortController();
    setError("");
    fetch(
      `/api/v1/companies/${company}/procurement-awards?limit=${PAGE}&offset=0`,
      { signal: abort.signal },
    )
      .then(async (response) => {
        if (!response.ok) throw new Error(failure);
        return (await response.json()) as Awards;
      })
      .then((result) => {
        if (abort.signal.aborted) return;
        setData(result);
        setItems(result.items);
      })
      .catch(() => {
        if (!abort.signal.aborted) setError(failure);
      });
    return () => abort.abort();
  }, [company, attempt]);

  async function more() {
    setLoading(true);
    try {
      const response = await fetch(
        `/api/v1/companies/${company}/procurement-awards?limit=${PAGE}&offset=${items.length}`,
      );
      if (!response.ok) throw new Error(failure);
      const result = (await response.json()) as Awards;
      setItems((current) => [...current, ...result.items]);
      setData(result);
    } catch {
      setError(failure);
    } finally {
      setLoading(false);
    }
  }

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
  if (!data || !data.available || !data.total) return null;
  const supplier = data.summary?.supplier;
  const buyer = data.summary?.buyer;
  return (
    <section className={open.activity} aria-label="Līgumi ārpus EIS">
      <div className="section-title">
        <h3>Līgumi ārpus EIS · IUB paziņojumi</h3>
      </div>
      <ul className={open.stats}>
        {supplier && <Summary label=" kā uzvarētājam" summary={supplier} />}
        {buyer && <Summary label=" kā pasūtītājam" summary={buyer} />}
      </ul>
      <ul className={styles.awards}>
        {items.map((item) => (
          <Award key={item.id} item={item} />
        ))}
      </ul>
      {data.has_more && (
        <p className={open.more}>
          <button className="text-action" disabled={loading} onClick={more}>
            Rādīt vēl · {number(data.total - items.length)}
          </button>
        </p>
      )}
      <p className={open.note}>{data.note}</p>
      <p className={open.note}>
        Avots:{" "}
        {data.sources?.map((source) => (
          <span key={source.key}>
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
