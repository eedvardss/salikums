import type { ReactNode } from "react";
import table from "../workbench/table.module.css";
import CompanyMark from "./company-mark";
import styles from "./pair-table.module.css";

export type PairRow = {
  label: string;
  values: [ReactNode, ReactNode];
  negative?: [boolean, boolean];
  current?: boolean;
};

/** One row per fact, one column per company. */
export default function PairTable({
  caption,
  names,
  rows,
  figures = false,
}: {
  /** For screen readers; the pane's heading names it for the rest. */
  caption: string;
  names: [string, string];
  rows: PairRow[];
  /** Amounts, set right-aligned. */
  figures?: boolean;
}) {
  return (
    <table
      className={`${table.table} ${styles.pair}`}
      data-figures={figures || undefined}
    >
      <caption className="sr-only">{caption}</caption>
      <thead>
        <tr>
          <td />
          {names.map((name, side) => (
            <th scope="col" key={side}>
              <span>
                <CompanyMark side={side as 0 | 1} /> {name}
              </span>
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.label} data-current={row.current || undefined}>
            <th scope="row">{row.label}</th>
            {row.values.map((value, side) => (
              <td
                key={side}
                className={row.negative?.[side] ? table.negative : undefined}
              >
                {value}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
