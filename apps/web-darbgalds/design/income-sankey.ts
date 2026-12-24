import styles from "./income-sankey.module.css";

export const classes: Record<string, string> = {
  ...styles,
  empty: "empty-inline",
};

export const colours = {
  income: "var(--chart-2)",
  expense: "var(--chart-4)",
  profit: "var(--positive)",
  loss: "var(--red)",
  tax: "var(--chart-3)",
  rounding: "var(--line-strong)",
  hub: "var(--line-strong)",
  text: "var(--ink)",
};
export const corners = { hub: 0, bar: 0 };

/** Names the diagram for screen readers. */
export const description = "Ieņēmumu un izmaksu diagramma";
