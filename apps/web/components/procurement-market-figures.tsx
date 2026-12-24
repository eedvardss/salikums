import Link from "next/link";
import { number, plural } from "@shared/lib/format";
import { percent } from "@shared/lib/procurement";
import { eurShort } from "@shared/lib/procurement-extras";
import type {
  MarketParty,
  ProcurementMarketData,
} from "@shared/lib/procurement-market";
import charts from "./charts.module.css";
import { sectionStyles as s } from "./section-ui";

/** One line: total value, period, competition and tenders open now. */
export function MarketSummary({ market }: { market: ProcurementMarketData }) {
  const { competition } = market;
  const lastYear = market.years?.at(-1)?.year;
  return (
    <p className={s.status}>
      {eurShort(market.total_amount ?? 0)} līgumcena{" "}
      {number(market.total_parts ?? 0)}{" "}
      {plural(market.total_parts ?? 0, "līguma daļā", "līguma daļās")}{" "}
      {market.from_year && lastYear
        ? `${market.from_year}.–${lastYear}. gadā`
        : ""}
      {competition?.average_offers != null &&
        ` · vidēji ${number(competition.average_offers, 1)} piedāvājumi uz daļu`}
      {competition?.single_offer_share != null &&
        ` · ${percent(competition.single_offer_share)} daļu ar vienu piedāvājumu`}
      {market.top5_share != null &&
        market.top5_share <= 1 &&
        ` · 5 lielākie piegādātāji saņēma ${percent(market.top5_share)} līgumcenas`}
      {" · "}
      <Link
        className={s.link}
        href={`/procurement/tenders?cpv=${market.cpv.slice(0, 2)}`}
      >
        {number(market.open_tenders ?? 0)}{" "}
        {plural(
          market.open_tenders ?? 0,
          "atvērts konkurss",
          "atvērti konkursi",
        )}{" "}
        šobrīd
      </Link>
    </p>
  );
}

/** Value per year, then the main suppliers and buyers. */
export function MarketFigures({ market }: { market: ProcurementMarketData }) {
  return (
    <>
      <YearAmounts years={market.years || []} />
      <div className={`${charts.pair} ${charts.pairEven}`}>
        {market.suppliers && market.suppliers.length > 0 && (
          <PartyRanking
            title="Lielākie piegādātāji"
            note="Līgumcena un daļa no jomas kopsummas"
            rows={market.suppliers}
          />
        )}
        {market.buyers && market.buyers.length > 0 && (
          <PartyRanking
            title="Lielākie pasūtītāji"
            note="Līgumcena un daļa no jomas kopsummas"
            rows={market.buyers}
          />
        )}
      </div>
      {market.note && (
        <details className={s.sources}>
          <summary>Kā aprēķināts</summary>
          <p>{market.note}</p>
        </details>
      )}
    </>
  );
}

function YearAmounts({
  years,
}: {
  years: NonNullable<ProcurementMarketData["years"]>;
}) {
  const peak = Math.max(...years.map((year) => year.amount), 1);
  return (
    <>
      <h2 className={s.sectionTitle}>
        Līgumcena pa gadiem
        <span>līguma daļu skaits un vispārīgās vienošanās</span>
      </h2>
      <ul className={charts.yearRows} aria-label="Līgumcena pa gadiem">
        {years.map((year) => (
          <li key={year.year}>
            <span>{year.year}</span>
            <span className={charts.track} aria-hidden="true">
              <i
                style={{
                  width: `${Math.max(1, (year.amount / peak) * 100)}%`,
                }}
              />
            </span>
            <span>
              <b>{eurShort(year.amount)}</b>{" "}
              <small>
                · {number(year.parts)} {plural(year.parts, "daļa", "daļas")}
                {year.frameworks > 0 && ` · ${number(year.frameworks)} vien.`}
              </small>
            </span>
          </li>
        ))}
      </ul>
    </>
  );
}

function PartyRanking({
  title,
  note,
  rows,
}: {
  title: string;
  note: string;
  rows: MarketParty[];
}) {
  const largest = Math.max(...rows.map((row) => row.amount), 1);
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
              <i style={{ width: `${(row.amount / largest) * 100}%` }} />
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}
