"use client";

import Link from "next/link";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { number, plural } from "@/lib/format";
import { percent } from "@/lib/procurement";
import { eurShort } from "@/lib/procurement-extras";
import charts from "./charts.module.css";
import { useFetched } from "./company-tab-ui";
import ProcurementHeader from "./procurement-header";
import {
  Facet,
  RailLinks,
  SectionLayout,
  sectionStyles as s,
} from "./section-ui";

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

function Ranking({
  title,
  note,
  rows,
}: {
  title: string;
  note: string;
  rows: Party[];
}) {
  const top = Math.max(...rows.map((r) => r.amount), 1);
  return (
    <section className={charts.block}>
      <h2>{title}</h2>
      <p>{note}</p>
      <ol className={charts.rank}>
        {rows.map((row) => (
          <li key={`${row.registration_number}-${row.name}`}>
            <span className={charts.name}>
              {row.registration_number && row.linked !== false ? (
                <Link href={`/company/${row.registration_number}`}>
                  {row.name}
                </Link>
              ) : (
                row.name
              )}
              <small>
                {number(row.parts)}{" "}
                {plural(row.parts, "līguma daļa", "līguma daļas")}
              </small>
            </span>
            <span className={charts.figure}>
              {eurShort(row.amount)}
              {row.share !== null && <small>{percent(row.share)}</small>}
            </span>
            <span className={charts.share} aria-hidden="true">
              <i style={{ width: `${(row.amount / top) * 100}%` }} />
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
  const divisions = [...(options.data?.divisions || [])].sort(
    (a, b) => b.parts - a.parts,
  );
  const trail = [2, 3, 4, 5]
    .filter((n) => n < cpv.length)
    .map((n) => cpv.slice(0, n));
  const years = current?.years || [];
  const peak = Math.max(...years.map((y) => y.amount), 1);
  const competition = current?.competition;
  const lastYear = years.length ? years[years.length - 1].year : null;

  const rail = (
    <>
      <Facet
        title="CPV joma"
        value={cpv.slice(0, 2)}
        onChange={open}
        options={divisions.map((d) => ({
          value: d.code,
          label: d.label || `CPV ${d.code}`,
          title: `CPV ${d.code}${d.label ? ` · ${d.label}` : ""}`,
          count: d.parts,
        }))}
      />
      <RailLinks>
        <Link href={`/procurement/tenders?cpv=${cpv.slice(0, 2)}`}>
          Atvērtie konkursi šajā jomā{" "}
          <ArrowRight size={13} aria-hidden="true" />
        </Link>
      </RailLinks>
    </>
  );

  return (
    <main id="main" className={`browse-page ${s.shell}`}>
      <ProcurementHeader view="market" />
      <SectionLayout rail={rail}>
        {error && (
          <p className={s.status}>
            {error}
            <button type="button" onClick={retry}>
              Mēģināt vēlreiz
            </button>
          </p>
        )}
        {!current && !error && (
          <p className={s.summary} role="status">
            <span>Ielādē tirgus pārskatu…</span>
          </p>
        )}
        {current && (
          <>
            {trail.length > 0 && (
              <nav className={s.trail} aria-label="CPV līmeņi">
                {trail.map((code) => (
                  <button key={code} type="button" onClick={() => open(code)}>
                    <ArrowLeft size={13} aria-hidden="true" /> CPV {code}
                  </button>
                ))}
              </nav>
            )}
            <h2 className={`${s.summary} ${s.summaryWide}`}>
              {current.label || `CPV ${current.cpv}`}{" "}
              <span>· CPV {current.cpv}</span>
            </h2>
            {current.available && (
              <p className={s.status}>
                {eurShort(current.total_amount ?? 0)} līgumcena{" "}
                {number(current.total_parts ?? 0)}{" "}
                {plural(
                  current.total_parts ?? 0,
                  "līguma daļā",
                  "līguma daļās",
                )}{" "}
                {current.from_year && lastYear
                  ? `${current.from_year}.–${lastYear}. gadā`
                  : ""}
                {competition?.average_offers != null &&
                  ` · vidēji ${number(competition.average_offers, 1)} piedāvājumi uz daļu`}
                {competition?.single_offer_share != null &&
                  ` · ${percent(competition.single_offer_share)} daļu ar vienu piedāvājumu`}
                {current.top5_share != null &&
                  current.top5_share <= 1 &&
                  ` · 5 lielākie piegādātāji saņēma ${percent(current.top5_share)} līgumcenas`}
                {" · "}
                <Link
                  className={s.link}
                  href={`/procurement/tenders?cpv=${current.cpv.slice(0, 2)}`}
                >
                  {number(current.open_tenders ?? 0)}{" "}
                  {plural(
                    current.open_tenders ?? 0,
                    "atvērts konkurss",
                    "atvērti konkursi",
                  )}{" "}
                  šobrīd
                </Link>
              </p>
            )}
            {current.children.length > 0 && (
              <section
                className={`${s.facet} ${s.columns}`}
                aria-label="Šaurākas jomas"
              >
                <h2>Šaurākas jomas</h2>
                <ul>
                  {current.children.map((child) => (
                    <li key={child.code}>
                      <button type="button" onClick={() => open(child.code)}>
                        <span>{child.label || `CPV ${child.code}`}</span>
                        <span className={s.count}>{number(child.parts)}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {!current.available ? (
              <p className={s.empty}>Šajā jomā IUB rezultātu paziņojumu nav.</p>
            ) : (
              <>
                <h2 className={s.sectionTitle}>
                  Līgumcena pa gadiem
                  <span>līguma daļu skaits un vispārīgās vienošanās</span>
                </h2>
                <ul
                  className={charts.yearRows}
                  aria-label="Līgumcena pa gadiem"
                >
                  {years.map((y) => (
                    <li key={y.year}>
                      <span>{y.year}</span>
                      <span className={charts.track} aria-hidden="true">
                        <i
                          style={{
                            width: `${Math.max(1, (y.amount / peak) * 100)}%`,
                          }}
                        />
                      </span>
                      <span>
                        <b>{eurShort(y.amount)}</b>{" "}
                        <small>
                          · {number(y.parts)} {plural(y.parts, "daļa", "daļas")}
                          {y.frameworks > 0 &&
                            ` · ${number(y.frameworks)} vien.`}
                        </small>
                      </span>
                    </li>
                  ))}
                </ul>
                <div className={`${charts.pair} ${charts.pairEven}`}>
                  {current.suppliers && current.suppliers.length > 0 && (
                    <Ranking
                      title="Lielākie piegādātāji"
                      note="Līgumcena un daļa no jomas kopsummas"
                      rows={current.suppliers}
                    />
                  )}
                  {current.buyers && current.buyers.length > 0 && (
                    <Ranking
                      title="Lielākie pasūtītāji"
                      note="Līgumcena un daļa no jomas kopsummas"
                      rows={current.buyers}
                    />
                  )}
                </div>
                {current.note && (
                  <details className={s.sources}>
                    <summary>Kā aprēķināts</summary>
                    <p>{current.note}</p>
                  </details>
                )}
              </>
            )}
          </>
        )}
      </SectionLayout>
    </main>
  );
}
