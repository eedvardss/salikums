/** The annual-report figures a visitor can chart, as [field, label]. */
export const metrics = [
  ["turnover", "Apgrozījums"],
  ["profit_after_tax", "Peļņa pēc nodokļiem"],
  ["assets", "Aktīvi"],
  ["employees", "Darbinieki"],
] as const;

export type Metric = (typeof metrics)[number][0];

export const metricLabel = (metric: Metric) =>
  metrics.find((m) => m[0] === metric)?.[1];
