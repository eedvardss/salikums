import type { ReactNode } from "react";
import table from "@/components/workbench/table.module.css";
import { Status, tab } from "@shared/components/company-tab-ui";
import layout from "./competitor-comparison.module.css";
import styles from "./competitor-table.module.css";

export { default as ViewSwitch } from "@/components/switch";

export const classes: Record<string, string> = {
  ...layout,
  ...styles,
  toolbar: tab.toolbar,
  table: `${table.table} ${table.stacked} ${table.largeSums} ${styles.table}`,
  number: table.number,
  negativeNumber: `${table.number} ${table.negative}`,
};

/** The ranking, or a note while its first rows load. */
export function TableFrame({
  waiting,
  children,
}: {
  waiting: boolean;
  children: ReactNode;
}) {
  return (
    <>
      {children}
      {waiting && <Status loading="Ielādē uzņēmumus…" />}
    </>
  );
}

/** The words of a link that leaves the profile. */
export function LinkText({ children }: { children: string }) {
  return children;
}
