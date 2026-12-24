import styles from "./company-mark.module.css";

/** Each side's line colour in the chart, repeated wherever the company is named. */
export const companyColors = ["var(--chart-1)", "var(--chart-2)"] as const;

export default function CompanyMark({ side }: { side: 0 | 1 }) {
  return (
    <i
      className={styles.mark}
      style={{ background: companyColors[side] }}
      aria-hidden="true"
    />
  );
}
