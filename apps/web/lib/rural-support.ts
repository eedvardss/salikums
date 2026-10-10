/**
 * LAD rural and fisheries support on the company page: wording and aggregation of what
 * /rural-support returns. The API owns matching (exact name + municipality) and filtering;
 * nothing here adds these amounts to EU-fund projects or procurement.
 */
import { date } from "./format.ts";

export type SupportSource = {
  key: string;
  kind: "eu_payments" | "crisis_aid" | "ejzf" | "ejzaf";
  title: string;
  publisher: string;
  dataset_url: string;
  resource_url: string;
  licence_id: string;
  year: number | null;
  period_label: string;
  period_start: string | null;
  period_end: string | null;
  partial: boolean;
  source_modified_at: string | null;
  acquired_at: string;
  row_count: number;
};

export type SupportYear = {
  source: string;
  year: number;
  fund: string;
  eu_amount: number | null;
  national_amount: number | null;
  lines: number;
};

export type SupportMeasure = {
  source: string;
  fund: string;
  measure_code: string;
  measure_name: string | null;
  eu_amount: number | null;
  national_amount: number | null;
};

export type FisheriesProject = {
  id: string;
  source: string;
  fund: string;
  beneficiary_name: string;
  measure_code: string | null;
  measure_name: string | null;
  title: string | null;
  project_start: string | null;
  project_end: string | null;
  public_funding: number | null;
  eu_funding: number | null;
  eu_rate: number | null;
  location: string | null;
  match_method: string | null;
};

export type RuralSupport = {
  available: boolean;
  registration_number: string;
  total: number;
  years: SupportYear[];
  measures: SupportMeasure[];
  items: { id: string }[];
  fisheries: {
    count: number;
    public_funding: number | null;
    items: FisheriesProject[];
  };
  sources: SupportSource[];
  notes: string[];
};

export const fundLabel = (fund: string) =>
  ({
    ELGF: "ELGF · Eiropas Lauksaimniecības garantiju fonds",
    ELFLA: "ELFLA · Eiropas Lauksaimniecības fonds lauku attīstībai",
    EJZF: "EJZF · Eiropas Jūrlietu un zivsaimniecības fonds",
    EJZAF: "EJZAF · Eiropas Jūrlietu, zvejniecības un akvakultūras fonds",
  })[fund] || fund;

const sum = (a: number | null, b: number | null) => (a ?? 0) + (b ?? 0);

/** Period title for a bar: a financial year or the calendar year paid so far. */
export function periodTitle(source: SupportSource) {
  if (source.kind === "eu_payments")
    return `${source.year}. fin. gads (${date(source.period_start)}–${date(source.period_end)})`;
  return source.partial
    ? `${source.year}. gads līdz ${date(source.period_end)}`
    : `${source.year}. gads`;
}

export type PeriodBar = {
  key: string;
  label: string;
  caption: string;
  title: string;
  eu: number;
  national: number;
  total: number;
  /** Heights as shares of the largest period, 0–100. */
  euHeight: number;
  nationalHeight: number;
};

/** One bar per published period, oldest first; EU and national shares stacked. */
export function periodBars(
  years: SupportYear[],
  sources: SupportSource[],
): PeriodBar[] {
  const bySource = new Map(sources.map((s) => [s.key, s]));
  const totals = new Map<string, { eu: number; national: number }>();
  for (const row of years) {
    const t = totals.get(row.source) ?? { eu: 0, national: 0 };
    t.eu += row.eu_amount ?? 0;
    t.national += row.national_amount ?? 0;
    totals.set(row.source, t);
  }
  const rows = [...totals]
    .flatMap(([key, t]) => {
      const source = bySource.get(key);
      return source ? [{ source, ...t }] : [];
    })
    .sort((a, b) => (a.source.year ?? 0) - (b.source.year ?? 0));
  const max = Math.max(0, ...rows.map((r) => r.eu + r.national));
  const height = (value: number) =>
    max > 0 && value > 0 ? Math.max(2, (value / max) * 100) : 0;
  return rows.map(({ source, eu, national }) => ({
    key: source.key,
    label: `${source.year}`,
    caption:
      source.kind === "eu_payments"
        ? "fin. gads"
        : `līdz ${date(source.period_end).slice(0, 5)}`,
    title: periodTitle(source),
    eu,
    national,
    total: eu + national,
    euHeight: height(eu),
    nationalHeight: height(national),
  }));
}

export type FundGroup = {
  fund: string;
  label: string;
  eu: number;
  national: number;
  total: number;
  measures: {
    code: string;
    name: string;
    eu: number;
    national: number;
    total: number;
  }[];
};

/** Funds with their measures, summed over all published periods, largest first. */
export function fundGroups(measures: SupportMeasure[]): FundGroup[] {
  const funds = new Map<string, Map<string, FundGroup["measures"][number]>>();
  for (const m of measures) {
    const group = funds.get(m.fund) ?? new Map();
    const row = group.get(m.measure_code) ?? {
      code: m.measure_code,
      name: m.measure_name || m.measure_code,
      eu: 0,
      national: 0,
      total: 0,
    };
    row.eu += m.eu_amount ?? 0;
    row.national += m.national_amount ?? 0;
    row.total = sum(row.eu, row.national);
    group.set(m.measure_code, row);
    funds.set(m.fund, group);
  }
  return [...funds]
    .map(([fund, rows]) => {
      const list = [...rows.values()].sort((a, b) => b.total - a.total);
      const eu = list.reduce((n, r) => n + r.eu, 0);
      const national = list.reduce((n, r) => n + r.national, 0);
      return {
        fund,
        label: fundLabel(fund),
        eu,
        national,
        total: eu + national,
        measures: list,
      };
    })
    .sort((a, b) => b.total - a.total);
}

/** Where a visitor can check the figures at the publisher. */
export const portalUrl = "https://eps.lad.gov.lv/payment_recipients";
