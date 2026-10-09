"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { date, number, plural } from "@/lib/format";
import {
  eur,
  eurShort,
  yearBars,
  type CatalogueOrders,
  type CatalogueSide,
} from "@/lib/procurement-extras";
import open from "./open-tenders.module.css";
import styles from "./procurement-extras.module.css";

const failure = "E-kataloga datus neizdevās ielādēt.";
const years = (first: number, last: number) =>
  first === last ? `${first}` : `${first}–${last}`;

function Side({
  title,
  partyTitle,
  side,
}: {
  title: string;
  partyTitle: string;
  side: CatalogueSide;
}) {
  const { totals } = side;
  const { bars, unit } = yearBars(side.years);
  return (
    <div className={`${open.block} ${styles.side}`}>
      <h3>
        {title} {years(totals.first_year, totals.last_year)}
      </h3>
      <p className={open.lead}>
        Pasūtīts <strong>{eur(totals.order_sum)}</strong>
        <span className={open.note}>
          {" "}
          · {number(totals.orders)}{" "}
          {plural(totals.orders, "pasūtījums", "pasūtījumi")},{" "}
          {number(totals.order_lines)}{" "}
          {plural(totals.order_lines, "pozīcija", "pozīcijas")},{" "}
          {number(totals.parties)}{" "}
          {plural(totals.parties, "darījuma partneris", "darījuma partneri")}
        </span>
      </p>
      {totals.delivery_sum != null && (
        <p className={open.note}>
          Kvalificētas piegādes atsevišķi: {eur(totals.delivery_sum)}
        </p>
      )}
      <p className={open.note}>Pasūtījumu summa pa gadiem, {unit}</p>
      <ol
        className={styles.bars}
        aria-label={`Pasūtījumu summa pa gadiem, ${unit}`}
      >
        {bars.map((bar) => (
          <li
            key={bar.year}
            title={`${bar.year}: ${eur(bar.order_sum)} pasūtīts, ${eur(bar.delivery_sum)} piegādāts`}
          >
            <b>{bar.label}</b>
            <span className={styles.track}>
              <i style={{ height: `${bar.height}%` }} />
            </span>
            <small>{bar.year}</small>
          </li>
        ))}
      </ol>
      <div className={open.columns}>
        {side.catalogues.length > 0 && (
          <div>
            <h4>Katalogi</h4>
            <ul className={open.ranked}>
              {side.catalogues.map((row) => (
                <li key={row.code}>
                  <span>
                    {row.label ?? row.code}
                    {row.label && (
                      <small className={styles.code}> {row.code}</small>
                    )}
                  </span>
                  <span>{eurShort(row.order_sum)}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
        {side.parties.length > 0 && (
          <div>
            <h4>{partyTitle}</h4>
            <ul className={open.ranked}>
              {side.parties.map((row) => (
                <li key={row.company.registration_number}>
                  {row.company.linked ? (
                    <Link href={`/company/${row.company.registration_number}`}>
                      {row.company.name}
                    </Link>
                  ) : (
                    <span>{row.company.name ?? "Ārpus UR kopijas"}</span>
                  )}
                  <span>{eurShort(row.order_sum)}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}

/** EIS e-catalogue orders as supplier and buyer; kept apart from procurement contracts. */
export default function CompanyCatalogueOrders({
  company,
}: {
  company: string;
}) {
  const [data, setData] = useState<CatalogueOrders | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setError("");
    fetch(`/api/v1/companies/${company}/catalogue-orders`, {
      signal: abort.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw new Error(failure);
        return (await response.json()) as CatalogueOrders;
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
  if (!data || !data.available || (!data.as_supplier && !data.as_buyer))
    return null;
  return (
    <section className={open.activity} aria-label="EIS e-katalogs">
      <div className="section-title">
        <h3>EIS e-katalogs · pasūtījumi</h3>
      </div>
      <p className={open.note}>{data.note}</p>
      {data.as_supplier && (
        <Side
          title="Pārdošana e-katalogā"
          partyTitle="Pasūtītāji"
          side={data.as_supplier}
        />
      )}
      {data.as_buyer && (
        <Side
          title="Pirkumi e-katalogā"
          partyTitle="Piegādātāji"
          side={data.as_buyer}
        />
      )}
      <p className={open.note}>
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
