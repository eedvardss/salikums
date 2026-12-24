import type { ReactNode } from "react";
import Link from "next/link";
import styles from "./ranking-list.module.css";

export type RankedRow = {
  key: string;
  name: ReactNode;
  href?: string | null;
  detail?: ReactNode;
  /** The value the bar is drawn from. */
  amount: number;
  figure: ReactNode;
  share?: string | null;
};

/** Names with their amounts; each bar is drawn against the largest one. */
export default function RankingList({ rows }: { rows: RankedRow[] }) {
  const largest = Math.max(...rows.map(({ amount }) => amount), 1);
  return (
    <ol className={styles.list}>
      {rows.map(({ key, name, href, detail, amount, figure, share }) => (
        <li key={key}>
          <span className={styles.name}>
            {href ? <Link href={href}>{name}</Link> : name}
            {detail && <small>{detail}</small>}
          </span>
          <span className={styles.figure}>
            {figure}
            {share && <small>{share}</small>}
          </span>
          <span
            aria-hidden="true"
            className={styles.bar}
            style={{ width: `${Math.max(1, (amount / largest) * 100)}%` }}
          />
        </li>
      ))}
    </ol>
  );
}
