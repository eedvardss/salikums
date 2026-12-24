import table from "@/components/workbench/table.module.css";
import styles from "./company-wages.module.css";

export const classes: Record<string, string> = {
  ...styles,
  table: table.table,
  number: table.number,
  unavailable: table.quiet,
};

/** What shows the chosen year's estimate on this site. */
export const yearFigure = "Rādītāju tabula";
