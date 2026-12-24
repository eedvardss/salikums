import type { Financial } from "./types";

export const reportKind = (type: string) =>
  (({ UGP: "individual", UKGP: "consolidated" }) as Record<string, string>)[
    type
  ] || type;
export function comparisonKinds(a: Financial[], b: Financial[]) {
  const kinds = [...new Set([...a, ...b].map((r) => reportKind(r.type)))];
  const shared = kinds.filter(
    (k) =>
      a.some((r) => reportKind(r.type) === k) &&
      b.some((r) => reportKind(r.type) === k),
  );
  const preferred = shared.includes("individual")
    ? "individual"
    : shared[0] || (kinds.includes("individual") ? "individual" : kinds[0]);
  return { kinds, preferred: preferred || "individual" };
}
export function comparisonYears(a: Financial[], b: Financial[], kind: string) {
  const years = (reports: Financial[]) =>
    reports.filter((r) => reportKind(r.type) === kind).map((r) => r.year);
  const left = years(a),
    right = years(b);
  const all = [...new Set([...left, ...right])].sort((a, b) => b - a);
  const common = all.filter((y) => left.includes(y) && right.includes(y));
  return { all, common, preferred: common[0] ?? all[0] };
}
export function comparisonReport(
  reports: Financial[],
  kind: string,
  year: number,
) {
  // Prefer the latest closing period; keep actual dates visible, never silently
  // substitute another year or mix consolidated and individual reports.
  return reports
    .filter((r) => reportKind(r.type) === kind && r.year === year)
    .sort(
      (a, b) =>
        String(b.period_end || "").localeCompare(String(a.period_end || "")) ||
        String(b.period_start || "").localeCompare(
          String(a.period_start || ""),
        ) ||
        String(b.raw?.metadata?.created_at || "").localeCompare(
          String(a.raw?.metadata?.created_at || ""),
        ) ||
        String(b.id).localeCompare(String(a.id), undefined, { numeric: true }),
    )[0];
}
export function comparisonUrl(left?: string, right?: string) {
  const params = new URLSearchParams();
  if (left) params.set("left", left);
  if (right && right !== left) params.set("right", right);
  return `/compare${params.size ? `?${params}` : ""}`;
}

export function comparisonTimeline(
  a: Financial[],
  b: Financial[],
  kind: string,
) {
  const years = comparisonYears(a, b, kind).all;
  if (!years.length) return [];
  const first = Math.min(...years),
    last = Math.max(...years);
  return Array.from({ length: last - first + 1 }, (_, index) => {
    const year = first + index;
    return {
      year,
      left: comparisonReport(a, kind, year),
      right: comparisonReport(b, kind, year),
    };
  });
}
export type ComparisonMetric =
  | "turnover"
  | "profit"
  | "profit_after_tax"
  | "extraordinary_dividends"
  | "assets"
  | "equity"
  | "liabilities"
  | "current_assets"
  | "current_liabilities"
  | "cash"
  | "employees";
export function comparisonChartValue(
  report: Financial | undefined,
  metric: ComparisonMetric,
  currency: string,
) {
  if (
    !report ||
    (metric !== "employees" &&
      (report.currency !== currency || currency === "UNKNOWN"))
  )
    return null;
  const value = report[metric];
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}
