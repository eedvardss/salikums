export type IndustrySort =
  "turnover" | "profit_after_tax" | "margin" | "employees";

export type IndustryCompany = {
  registration_number: string;
  name: string;
  industry: string | null;
  industry_year: string | null;
  turnover: number | null;
  profit_after_tax: number | null;
  margin: number | null;
  employees: number | null;
  report_id: string | null;
  rank: number | null;
};

export type IndustryComparison = {
  company: IndustryCompany;
  items: IndustryCompany[];
  year: number;
  industry: string;
  /** Other companies; this remains the pagination denominator. */
  total: number;
  /** Full eligible ranking, including the selected company when eligible. */
  ranked_total: number;
  snapshot_at: string;
  has_more: boolean;
  company_rank_reason?:
    "inactive" | "missing_report" | "missing_size_reference";
  reason?: string;
  benchmarks?: PeerBenchmarks;
};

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

export type IndustryDisplayRow =
  | { kind: "company"; company: IndustryCompany }
  | { kind: "gap"; from: number; to: number };

/** Keep the selected company at its actual position, without implying skipped rows are loaded. */
export function industryDisplayRows(
  result: IndustryComparison,
): IndustryDisplayRow[] {
  const companies = new Map(
    result.items.map((company) => [company.registration_number, company]),
  );
  companies.set(result.company.registration_number, result.company);
  const ordered = [...companies.values()].sort(
    (left, right) =>
      (left.rank ?? Infinity) - (right.rank ?? Infinity) ||
      left.registration_number.localeCompare(right.registration_number),
  );
  const rows: IndustryDisplayRow[] = [];
  let previousRank = 0;
  for (const company of ordered) {
    if (company.rank != null) {
      if (company.rank > previousRank + 1) {
        rows.push({
          kind: "gap",
          from: previousRank + 1,
          to: company.rank - 1,
        });
      }
      previousRank = company.rank;
    }
    rows.push({ kind: "company", company });
  }
  return rows;
}
