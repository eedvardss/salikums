import type { ProcurementCompany, ProcurementSource } from "./procurement";

/** A counterparty; `linked` means its company page exists. */
export type Counterparty = ProcurementCompany & { linked: boolean };

/** An IUB contract award that EIS does not publish. */
export type AwardItem = {
  id: string;
  role: "supplier" | "buyer";
  source: "iub";
  title: string;
  reference: string | null;
  lot: string | null;
  contract_reference: string | null;
  counterparty: Counterparty | null;
  amount: number | null;
  /** `tender`: winning tender value; `framework_maximum`: shared ceiling. */
  amount_kind: "tender" | "framework_maximum" | null;
  currency: string | null;
  framework: boolean;
  date: string | null;
  ends_on: string | null;
  subject_type: string | null;
  cpv_code: string | null;
  iub_url: string | null;
  eis_url: string | null;
};
export type AwardSummary = {
  awards: number;
  tender_awards: number;
  framework_awards: number;
  tender_sum: number;
  first_year: number | null;
  last_year: number | null;
};
export type Awards = {
  available: boolean;
  registration_number: string;
  summary?: Partial<Record<"supplier" | "buyer", AwardSummary>>;
  items: AwardItem[];
  total: number;
  has_more?: boolean;
  sources?: ProcurementSource[];
  note?: string;
};

export type CatalogueTotals = {
  order_sum: number | null;
  orders: number;
  order_lines: number;
  delivery_sum: number | null;
};
export type CatalogueSide = {
  years: ({ year: number } & CatalogueTotals)[];
  totals: CatalogueTotals & {
    first_year: number;
    last_year: number;
    parties: number;
  };
  catalogues: ({ code: string; label: string | null } & CatalogueTotals)[];
  parties: ({ company: Counterparty } & CatalogueTotals)[];
};
export type CatalogueOrders = {
  available: boolean;
  registration_number: string;
  as_supplier?: CatalogueSide | null;
  as_buyer?: CatalogueSide | null;
  sources?: ProcurementSource[];
  note?: string;
};

export type ConstructionYear = {
  year: number;
  submitted_on: string | null;
  works_lv: number | null;
  works_abroad: number | null;
  services_lv: number | null;
  services_abroad: number | null;
  revenue: number | null;
  staff: number | null;
  subcontracted_share: number | null;
};
export type Construction = {
  available: boolean;
  registration_number: string;
  register?: {
    register_number: string | null;
    status: string;
    status_since: string | null;
    registered_on: string | null;
    class: string | null;
    class_since: string | null;
    areas: number;
  } | null;
  years: ConstructionYear[];
  specialists?: number | null;
  sources?: ProcurementSource[];
  note?: string;
};

export type ConstructionCase = {
  case_number: string;
  stage: string;
  active: boolean;
  construction_kind: string | null;
  application_type: string | null;
  name: string | null;
  authority: string | null;
  created_on: string | null;
};
export type ConstructionCases = {
  available: boolean;
  kind: "building" | "parcel";
  reference: string;
  count?: number;
  active?: number;
  items?: ConstructionCase[];
  bis_url?: string;
  sources?: ProcurementSource[];
};

const euro = new Intl.NumberFormat("lv-LV", {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
});
/** Whole euros; null stays "—" so a missing figure is never a zero. */
export const eur = (value: number | null | undefined) =>
  value == null ? "—" : euro.format(value);

/** Compact euros for chart labels: 1,3 milj. €, 450 tūkst. €. */
export function eurShort(value: number | null | undefined) {
  if (value == null) return "—";
  const number = (n: number, digits = 1) =>
    new Intl.NumberFormat("lv-LV", { maximumFractionDigits: digits }).format(n);
  if (Math.abs(value) >= 1_000_000_000)
    return `${number(value / 1_000_000_000, 2)} mljrd. €`;
  if (Math.abs(value) >= 1_000_000)
    return `${number(value / 1_000_000)} milj. €`;
  if (Math.abs(value) >= 10_000) return `${number(value / 1_000)} tūkst. €`;
  return eur(value);
}

/** The amount of an award as shown in a row, with what the figure is. */
export function awardAmount(
  item: Pick<AwardItem, "amount" | "amount_kind" | "currency">,
) {
  if (item.amount == null || !item.amount_kind) return null;
  const text =
    item.currency && item.currency !== "EUR"
      ? `${item.amount} ${item.currency}`
      : eur(item.amount);
  return item.amount_kind === "framework_maximum"
    ? { text, label: "Ietvara maksimālā summa" }
    : { text, label: "Uzvarējušā piedāvājuma summa" };
}

/** One unit for a whole chart, so bar labels stay short: milj. €, tūkst. € or €. */
function barUnit(max: number) {
  if (max >= 1_000_000)
    return { divisor: 1_000_000, unit: "milj. €", digits: 2 };
  if (max >= 1_000) return { divisor: 1_000, unit: "tūkst. €", digits: 0 };
  return { divisor: 1, unit: "€", digits: 0 };
}

/** Bars relative to the largest year with short labels in one shared unit; a missing sum draws no bar. */
export function yearBars<T extends { year: number; order_sum: number | null }>(
  years: T[],
) {
  const max = Math.max(0, ...years.map((y) => y.order_sum ?? 0));
  const { divisor, unit, digits } = barUnit(max);
  const format = new Intl.NumberFormat("lv-LV", {
    maximumFractionDigits: digits,
  });
  return {
    unit,
    bars: years.map((y) => ({
      ...y,
      label: y.order_sum == null ? "—" : format.format(y.order_sum / divisor),
      height:
        max > 0 && y.order_sum
          ? Math.max(3, Math.round((y.order_sum / max) * 100))
          : 0,
    })),
  };
}

/** Share as a percentage with no decimals, e.g. 0.287 → "29 %". */
export const sharePercent = (share: number | null | undefined) =>
  share == null ? null : `${Math.round(share * 100)} %`;

/** BIS has no per-case page address in the open data; the public search is the target. */
export const bisSafeUrl = (value: unknown) =>
  typeof value === "string" && value.startsWith("https://bis.gov.lv/")
    ? value
    : "https://bis.gov.lv/bisp/lv/planned_constructions";
