import Link from "next/link";
import { ArrowRight } from "lucide-react";
import {
  type RankingItem,
  type RankingMetric,
  type RankingResult,
  metricValue,
  rankDescription,
  rankLabel,
  shareLabel,
} from "@shared/lib/rankings";
import styles from "./company-rankings.module.css";

export default function RankingsTable({ result }: { result: RankingResult }) {
  const topShare = result.items.reduce(
    (top, item) => Math.max(top, item.share ?? 0),
    0,
  );
  return (
    <table className={styles.table}>
      <caption className="sr-only">
        {result.metric.label} · {result.year}. gada individuālie pārskati EUR;
        vienādām vērtībām dalīta vieta
      </caption>
      <thead>
        <tr>
          <th scope="col">Vieta</th>
          <th scope="col">Uzņēmums</th>
          <th scope="col">
            {result.metric.label} · {result.year}
          </th>
          {result.metric.share && (
            <th scope="col" className={styles.shareHeading}>
              Daļa kohortā
            </th>
          )}
        </tr>
      </thead>
      <tbody>
        {result.items.map((item) => (
          <RankingRow
            key={item.registration_number}
            item={item}
            metric={result.metric}
            topShare={topShare}
          />
        ))}
      </tbody>
    </table>
  );
}

function RankingRow({
  item,
  metric,
  topShare,
}: {
  item: RankingItem;
  metric: RankingMetric;
  /** The largest share in the list; bars are drawn relative to it. */
  topShare: number;
}) {
  return (
    <tr>
      <td className={styles.rank} title={rankDescription(item)}>
        <span aria-hidden="true">{rankLabel(item)}</span>
        <span className="sr-only">{rankDescription(item)}</span>
      </td>
      <td>
        <Link
          className={styles.name}
          href={`/company/${item.registration_number}`}
        >
          {item.name}
          <ArrowRight size={14} aria-hidden="true" />
        </Link>
        <p className={styles.meta}>
          {item.industry ? (
            <span
              title={
                item.industry_year
                  ? `VID ${item.industry_year}. gada ieraksts`
                  : undefined
              }
            >
              NACE {item.industry}
              {item.industry_name ? ` · ${item.industry_name}` : ""}
            </span>
          ) : (
            <span>Bez VID NACE koda</span>
          )}
          {item.territory && <span>{item.territory}</span>}
          {item.status !== "active" && <span>Neaktīvs</span>}
        </p>
      </td>
      <td className={styles.value}>{metricValue(item.value, metric.unit)}</td>
      {metric.share && (
        <td className={styles.share}>
          {item.share != null && (
            <>
              <span>{shareLabel(item.share)}</span>
              <span className={styles.bar} aria-hidden="true">
                <span
                  style={{
                    width: `${topShare ? Math.max((item.share / topShare) * 100, 1) : 0}%`,
                  }}
                />
              </span>
            </>
          )}
        </td>
      )}
    </tr>
  );
}
