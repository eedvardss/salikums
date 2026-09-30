import type { IndustryComparison, IndustrySort } from "./industry-comparison";

export type PeerMetric = {
  count: number;
  missing_count: number;
  q1: number | null;
  median: number | null;
  q3: number | null;
  iqr: number | null;
  selected_value: number | null;
  selected_percentile: number | null;
};

export type PeerBenchmarks = {
  population_count: number;
  selected_excluded: true;
  quantile_method: "linear_n_minus_1";
  percentile_method: "midrank";
  report_basis: "individual_calendar_year_EUR";
  metrics: Record<IndustrySort, PeerMetric>;
};

export type BenchmarkedIndustryComparison = IndustryComparison & {
  benchmarks?: PeerBenchmarks;
};
