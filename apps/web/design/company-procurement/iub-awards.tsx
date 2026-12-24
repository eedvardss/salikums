import Link from "next/link";
import { date, number, plural } from "@shared/lib/format";
import {
  awardAmount,
  eurShort,
  type AwardItem,
  type Awards,
  type AwardSummary,
} from "@shared/lib/procurement-extras";
import { Block, More, tab } from "../company-tab-ui";
import styles from "../company-procurement.module.css";

/** One role's award count, with the tender sum (framework maximums left out) when known. */
function AwardSummaryLine({
  label,
  summary,
}: {
  label: string;
  summary: AwardSummary;
}) {
  return (
    <span>
      {label} {number(summary.awards)}
      {summary.tender_awards > 0 && summary.tender_sum > 0 && (
        <>
          {" "}
          · {eurShort(summary.tender_sum)}
          {summary.framework_awards > 0 &&
            `, bez ${number(summary.framework_awards)} ietvara ${plural(summary.framework_awards, "līguma", "līgumiem")}`}
        </>
      )}
    </span>
  );
}

/** One IUB contract award with its counterparty, date, lot and amount. */
function Award({ item }: { item: AwardItem }) {
  const amount = awardAmount(item);
  const other = item.counterparty;
  const link = item.iub_url ?? item.eis_url;
  return (
    <li className={tab.row}>
      <div className={tab.main}>
        <p className={`${tab.title} ${styles.clamp}`}>
          {link ? (
            <a href={link} target="_blank" rel="noreferrer">
              {item.title}
            </a>
          ) : (
            item.title
          )}
        </p>
        <p className={tab.sub}>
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
        </p>
      </div>
      <div className={tab.end}>
        <span>{amount ? amount.text : "—"}</span>
        {amount && item.amount_kind === "framework_maximum" && (
          <small>ietvara maksimums</small>
        )}
      </div>
    </li>
  );
}

/** IUB contract awards that EIS does not publish, with a summary line per role. */
export function IubAwards({
  awards,
  items,
  loading,
  onMore,
}: {
  awards: Awards;
  items: AwardItem[];
  loading: boolean;
  onMore: () => void;
}) {
  const supplier = awards.summary?.supplier;
  const buyer = awards.summary?.buyer;
  return (
    <Block title="Līgumi ārpus EIS · IUB">
      <p className={`${tab.sub} ${styles.lead}`}>
        {supplier && (
          <AwardSummaryLine label="Kā uzvarētājam" summary={supplier} />
        )}
        {buyer && <AwardSummaryLine label="Kā pasūtītājam" summary={buyer} />}
      </p>
      <ul className={tab.list}>
        {items.map((item) => (
          <Award key={item.id} item={item} />
        ))}
      </ul>
      <More
        left={awards.total - items.length}
        busy={loading}
        onClick={onMore}
      />
    </Block>
  );
}
