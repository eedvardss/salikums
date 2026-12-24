import styles from "@design/indicator-table.module.css";
import { number } from "../../lib/format";
import type { IndicatorPage } from "../../lib/public-money";

/** Planned and reached values of a project, one indicator a row. */
export default function IndicatorTable({
  items,
}: {
  items: IndicatorPage["items"];
}) {
  return (
    <table className={styles.table}>
      <thead>
        <tr>
          <th scope="col">Rādītājs</th>
          <th scope="col" className={styles.number}>
            Plānots
          </th>
          <th scope="col" className={styles.number}>
            Sasniegts
          </th>
        </tr>
      </thead>
      <tbody>
        {items.map((item) => (
          <tr key={item.id}>
            <th scope="row">
              {item.label}
              <small>
                {[
                  item.kind,
                  item.category,
                  item.unit,
                  item.deadline_text && `Termiņš: ${item.deadline_text}`,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </small>
            </th>
            <td className={styles.number}>
              {item.planned == null ? "—" : number(item.planned, 2)}
            </td>
            <td className={styles.number}>
              {item.achieved == null ? (
                <span className={styles.unknown}>Nav publicēts</span>
              ) : (
                number(item.achieved, 2)
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
