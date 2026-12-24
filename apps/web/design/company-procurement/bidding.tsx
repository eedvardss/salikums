import Link from "next/link";
import { date, number, plural } from "@shared/lib/format";
import { percent, type ProcurementActivity } from "@shared/lib/procurement";
import { yearSpan } from "@shared/lib/company-procurement";
import { Block, Chip, More, Stats, tab, useReveal } from "../company-tab-ui";
import { Buyer } from "@shared/components/company-procurement/links";
import { Ranked } from "./ranked-list";
import styles from "../company-procurement.module.css";

type Bidding = NonNullable<ProcurementActivity["bidding"]>;

/** Where the company bids as a supplier: frequent competitors, buyers bid with, recent bids. */
export function Participation({ bidding }: { bidding: Bidding }) {
  const { count, more } = useReveal(5, 10);
  return (
    <>
      {bidding.co_bidders.length > 0 && (
        <Block title="Biežākie konkurenti">
          <Ranked
            rows={bidding.co_bidders.map((row) => ({
              key: row.company.registration_number,
              name: (
                <Link href={`/company/${row.company.registration_number}`}>
                  {row.company.name}
                </Link>
              ),
              figure: `${number(row.shared_procurements)} ${plural(
                row.shared_procurements,
                "kopīgs iepirkums",
                "kopīgi iepirkumi",
              )}`,
            }))}
          />
        </Block>
      )}
      {bidding.buyers.length > 0 && (
        <Block title="Pasūtītāji, kuros piedalījies">
          <Ranked
            rows={bidding.buyers.map((row) => ({
              key: row.buyer.registration_number,
              name: <Buyer buyer={row.buyer} />,
              figure: `${number(row.procurements)} ${plural(
                row.procurements,
                "iepirkums",
                "iepirkumi",
              )} · uzvarēti ${number(row.won)}`,
            }))}
          />
        </Block>
      )}
      {bidding.recent.length > 0 && (
        <Block title="Pēdējās dalības">
          <ul className={tab.list}>
            {bidding.recent.slice(0, count).map((row) => (
              <li className={tab.row} key={row.procurement_id}>
                <div className={tab.main}>
                  <p className={`${tab.title} ${styles.clamp}`}>
                    <a href={row.eis_url} target="_blank" rel="noreferrer">
                      {row.title || row.reference || "EIS iepirkums"}
                    </a>
                  </p>
                  <p className={tab.sub}>
                    {row.buyer && <Buyer buyer={row.buyer} />}
                    {row.opened_on
                      ? ` · ${date(row.opened_on)}`
                      : row.year
                        ? ` · ${row.year}`
                        : ""}
                    {row.lots > 1
                      ? ` · ${number(row.lots)} ${plural(row.lots, "daļa", "daļas")}`
                      : ""}
                  </p>
                </div>
                <div className={tab.end}>
                  <Chip tone={row.won_lots > 0 ? "ok" : "quiet"}>
                    {row.won_lots > 0
                      ? row.lots > 1
                        ? `Līgums ${number(row.won_lots)} ${plural(row.won_lots, "daļai", "daļām")}`
                        : "Līgums noslēgts"
                      : "Līgums nav publicēts"}
                  </Chip>
                </div>
              </li>
            ))}
          </ul>
          <More left={bidding.recent.length - count} onClick={more} />
        </Block>
      )}
    </>
  );
}

/** Offers the company received in its own procurements as buyer. */
export function Offers({
  competition,
}: {
  competition: NonNullable<ProcurementActivity["competition"]>;
}) {
  return (
    <Block
      title="Piedāvājumi pasūtītāja iepirkumos"
      aside={yearSpan(competition.first_year, competition.last_year)}
    >
      <Stats
        items={[
          {
            label: "Vidēji piedāvājumi uz daļu",
            value:
              competition.average_offers != null
                ? number(competition.average_offers, 1)
                : "—",
          },
          {
            label: "Ar vienu piedāvājumu",
            value:
              competition.single_offer_share != null
                ? percent(competition.single_offer_share)
                : "—",
            hint: `${number(competition.single_offer)} no ${number(competition.with_offers)}`,
          },
          competition.no_offers > 0 && {
            label: "Daļas bez piedāvājumiem",
            value: number(competition.no_offers),
          },
        ]}
      />
    </Block>
  );
}
