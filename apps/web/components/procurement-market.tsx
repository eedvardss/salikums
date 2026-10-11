"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { number, plural } from "@/lib/format";
import { percent } from "@/lib/procurement";
import { eurShort } from "@/lib/procurement-extras";
import ProcurementHeader from "./procurement-header";
import Select from "./select";
import { useFetched } from "./company-tab-ui";
import styles from "./procurement-market.module.css";

type Party = {
  registration_number: string | null;
  name: string;
  parts: number;
  amount: number;
  share: number | null;
  linked?: boolean;
};

type Market = {
  available: boolean;
  cpv: string;
  label: string | null;
  from_year?: number;
  years?: { year: number; parts: number; frameworks: number; amount: number }[];
  total_amount?: number;
  total_parts?: number;
  suppliers?: Party[];
  top5_share?: number | null;
  buyers?: Party[];
  competition?: {
    parts: number;
    average_offers: number | null;
    single_offer_share: number | null;
  };
  open_tenders?: number;
  children: { code: string; label: string | null; parts: number }[];
  note?: string;
};

type Options = {
  divisions: { code: string; label: string | null; parts: number }[];
};

const cpvOf = (value: string | null) =>
  value && /^[0-9]{2,5}$/.test(value) ? value : "45";

function Parties({ title, rows }: { title: string; rows: Party[] }) {
  return (
    <section className={styles.parties}>
      <h2>{title}</h2>
      <ol>
        {rows.map((row) => (
          <li key={`${row.registration_number}-${row.name}`}>
            <span className={styles.name}>
              {row.registration_number && row.linked !== false ? (
                <Link href={`/company/${row.registration_number}`}>
                  {row.name}
                </Link>
              ) : (
                row.name
              )}
            </span>
            <span className={styles.figure}>
              {eurShort(row.amount)}
              {row.share !== null && <small>{percent(row.share)}</small>}
            </span>
            <span className={styles.count}>
              {number(row.parts)}{" "}
              {plural(row.parts, "līguma daļa", "līguma daļas")}
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}

/** One CPV market from IUB result notices: value per year, competition, main suppliers and buyers. */
export default function ProcurementMarket() {
  const params = useSearchParams();
  const router = useRouter();
  const cpv = cpvOf(params.get("cpv"));
  const open = (code: string) =>
    router.push(`/procurement/market?cpv=${code}`, { scroll: false });
  const options = useFetched<Options>(
    "/api/v1/procurement/market/options",
    "Jomu sarakstu neizdevās ielādēt.",
  );
  const { data, error, retry } = useFetched<Market>(
    `/api/v1/procurement/market?cpv=${cpv}`,
    "Tirgus pārskatu neizdevās ielādēt.",
  );
  const current = data && data.cpv === cpv ? data : null;
  const divisions = options.data?.divisions || [];
  const trail = [2, 3, 4, 5]
    .filter((n) => n < cpv.length)
    .map((n) => cpv.slice(0, n));
  const years = current?.years || [];
  const peak = Math.max(...years.map((y) => y.amount), 1);
  const competition = current?.competition;
  return (
    <main id="main" className={`browse-page ${styles.page}`}>
      <ProcurementHeader view="market" />
      <div className={styles.controls}>
        <Select
          label="CPV joma"
          value={cpv.slice(0, 2)}
          options={divisions.map((d) => ({
            value: d.code,
            label: `${d.code} · ${d.label || "CPV " + d.code} · ${number(d.parts)}`,
            triggerLabel: `${d.code} · ${d.label || "CPV " + d.code}`,
          }))}
          onValueChange={open}
        />
        {trail.length > 0 && (
          <nav className={styles.trail} aria-label="CPV līmeņi">
            {trail.map((code) => (
              <button key={code} type="button" onClick={() => open(code)}>
                CPV {code}
              </button>
            ))}
          </nav>
        )}
      </div>
      {error && (
        <p className={styles.empty}>
          {error}{" "}
          <button type="button" className="quiet-toggle" onClick={retry}>
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      {!current && !error && (
        <p className={styles.empty} role="status">
          Ielādē tirgus pārskatu…
        </p>
      )}
      {current && (
        <>
          <header className={styles.title}>
            <h2>{current.label || `CPV ${current.cpv}`}</h2>
            <span>
              CPV {current.cpv}
              {current.from_year
                ? ` · IUB rezultātu paziņojumi kopš ${current.from_year}. gada`
                : ""}
            </span>
          </header>
          {current.children.length > 0 && (
            <ul className={styles.children} aria-label="Šaurākas jomas">
              {current.children.map((child) => (
                <li key={child.code}>
                  <button type="button" onClick={() => open(child.code)}>
                    {child.label || `CPV ${child.code}`}{" "}
                    <span>{number(child.parts)}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          {!current.available ? (
            <p className={styles.empty}>
              Šajā jomā IUB rezultātu paziņojumu nav.
            </p>
          ) : (
            <>
              <dl className={styles.stats}>
                <div>
                  <dt>Līgumcena kopā</dt>
                  <dd>{eurShort(current.total_amount ?? 0)}</dd>
                  <small>
                    {number(current.total_parts ?? 0)}{" "}
                    {plural(
                      current.total_parts ?? 0,
                      "līguma daļa",
                      "līguma daļas",
                    )}
                  </small>
                </div>
                {competition?.average_offers !== null &&
                  competition?.average_offers !== undefined && (
                    <div>
                      <dt>Piedāvājumi uz daļu</dt>
                      <dd>{number(competition.average_offers, 1)}</dd>
                      <small>vidēji, {number(competition.parts)} daļās</small>
                    </div>
                  )}
                {competition?.single_offer_share !== null &&
                  competition?.single_offer_share !== undefined && (
                    <div>
                      <dt>Viens piedāvājums</dt>
                      <dd>{percent(competition.single_offer_share)}</dd>
                      <small>daļu īpatsvars</small>
                    </div>
                  )}
                {current.top5_share !== null &&
                  current.top5_share !== undefined &&
                  current.top5_share <= 1 && (
                    <div>
                      <dt>5 lielākie piegādātāji</dt>
                      <dd>{percent(current.top5_share)}</dd>
                      <small>no līgumcenas</small>
                    </div>
                  )}
                <div>
                  <dt>Atvērtie konkursi</dt>
                  <dd>
                    <Link
                      href={`/procurement/tenders?cpv=${current.cpv.slice(0, 2)}`}
                    >
                      {number(current.open_tenders ?? 0)}
                    </Link>
                  </dd>
                  <small>šobrīd</small>
                </div>
              </dl>
              <ul className={styles.years} aria-label="Līgumcena pa gadiem">
                {years.map((y) => (
                  <li key={y.year}>
                    <span>{y.year}</span>
                    <span className={styles.bar} aria-hidden="true">
                      <i
                        style={{
                          width: `${Math.max(2, (y.amount / peak) * 100)}%`,
                        }}
                      />
                    </span>
                    <span className={styles.yearValue}>
                      {eurShort(y.amount)} · {number(y.parts)}{" "}
                      {plural(y.parts, "daļa", "daļas")}
                      {y.frameworks > 0 && (
                        <small>
                          {" "}
                          · {number(y.frameworks)} vispārīgās vienošanās
                        </small>
                      )}
                    </span>
                  </li>
                ))}
              </ul>
              <div className={styles.columns}>
                {current.suppliers && current.suppliers.length > 0 && (
                  <Parties
                    title="Lielākie piegādātāji"
                    rows={current.suppliers}
                  />
                )}
                {current.buyers && current.buyers.length > 0 && (
                  <Parties title="Lielākie pasūtītāji" rows={current.buyers} />
                )}
              </div>
              {current.note && (
                <details className={styles.note}>
                  <summary>Kā aprēķināts</summary>
                  <p>{current.note}</p>
                </details>
              )}
            </>
          )}
        </>
      )}
    </main>
  );
}
