import Link from "next/link";
import {
  type RankingResult,
  metricValue,
  rankDescription,
  rankLabel,
  shareLabel,
} from "@shared/lib/rankings";
import table from "../workbench/table.module.css";
import styles from "./rankings-table.module.css";

/** The ranked companies; a share's bar is drawn against the largest share. */
export default function RankingsTable({
  result,
  rowProps,
}: {
  result: RankingResult;
  rowProps: (index: number) => object;
}) {
  const { metric, year, items } = result;
  const topShare = Math.max(...items.map((item) => item.share ?? 0));
  return (
    <table className={table.table}>
      <caption className="sr-only">
        {metric.label} · {year}. gada individuālie pārskati EUR; vienādām
        vērtībām dalīta vieta
      </caption>
      <thead>
        <tr>
          <th scope="col" className={styles.rank}>
            Vieta
          </th>
          <th scope="col">Uzņēmums</th>
          <th scope="col" className={table.number}>
            {metric.label}
          </th>
          {metric.share && (
            <th scope="col" className={styles.share}>
              Daļa kohortā
            </th>
          )}
        </tr>
      </thead>
      <tbody>
        {items.map((item, index) => (
          <tr key={item.registration_number} {...rowProps(index)}>
            <td className={styles.rank} title={rankDescription(item)}>
              <span aria-hidden="true">{rankLabel(item)}</span>
              <span className="sr-only">{rankDescription(item)}</span>
            </td>
            <th scope="row">
              <Link href={`/company/${item.registration_number}`}>
                {item.name}
              </Link>
              <small
                title={
                  item.industry_year
                    ? `Nozare: VID ${item.industry_year}. gada ieraksts`
                    : undefined
                }
              >
                {[
                  item.industry ? `NACE ${item.industry}` : "Bez VID NACE koda",
                  item.industry && item.industry_name,
                  item.territory,
                  item.status !== "active" && "Neaktīvs",
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </small>
            </th>
            <td className={table.number}>
              {metricValue(item.value, metric.unit)}
            </td>
            {metric.share && (
              <td className={styles.share}>
                {item.share != null && (
                  <>
                    {shareLabel(item.share)}
                    <i
                      aria-hidden="true"
                      style={{
                        width: `${topShare ? Math.max((item.share / topShare) * 100, 1) : 0}%`,
                      }}
                    />
                  </>
                )}
              </td>
            )}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
