import Link from "next/link";
import { number, plural } from "@shared/lib/format";
import {
  eur,
  eurShort,
  yearBars,
  type CatalogueSide,
} from "@shared/lib/procurement-extras";
import { yearSpan } from "@shared/lib/company-procurement";
import { Block, Stats, tab } from "@design/company-tab-ui";
import { Ranked } from "@design/company-procurement/ranked-list";
import styles from "@design/company-procurement.module.css";

/** EIS e-catalogue orders for one side (sales or purchases): totals, yearly bars, top catalogues and partners. */
export function CatalogueSideBlock({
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
    <Block title={title} aside={yearSpan(totals.first_year, totals.last_year)}>
      <Stats
        items={[
          {
            label: "Pasūtīts",
            value: eur(totals.order_sum),
            hint: `${number(totals.orders)} ${plural(totals.orders, "pasūtījums", "pasūtījumi")} · ${number(totals.order_lines)} ${plural(totals.order_lines, "pozīcija", "pozīcijas")} · ${number(totals.parties)} ${plural(totals.parties, "partneris", "partneri")}`,
          },
          totals.delivery_sum != null && {
            label: "Kvalificētas piegādes",
            value: eur(totals.delivery_sum),
          },
        ]}
      />
      {bars.length > 1 && (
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
      )}
      <div className={styles.cols}>
        {side.catalogues.length > 0 && (
          <div>
            <p className={styles.subhead}>Katalogi</p>
            <Ranked
              rows={side.catalogues.map((row) => ({
                key: row.code,
                name: (
                  <>
                    {row.label ?? row.code}
                    {row.label && (
                      <span className={tab.muted}> · {row.code}</span>
                    )}
                  </>
                ),
                figure: eurShort(row.order_sum),
              }))}
            />
          </div>
        )}
        {side.parties.length > 0 && (
          <div>
            <p className={styles.subhead}>{partyTitle}</p>
            <Ranked
              rows={side.parties.map((row) => ({
                key: row.company.registration_number,
                name: row.company.linked ? (
                  <Link href={`/company/${row.company.registration_number}`}>
                    {row.company.name}
                  </Link>
                ) : (
                  (row.company.name ?? "Ārpus UR kopijas")
                ),
                figure: eurShort(row.order_sum),
              }))}
            />
          </div>
        )}
      </div>
    </Block>
  );
}
