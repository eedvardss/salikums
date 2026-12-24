import type { Profile } from "./types";

/** One year's or quarter's taxes as VID publishes them. */
export type TaxRow = {
  period: string;
  total_paid: number | null;
  personal_income_tax: number | null;
  social_insurance: number | null;
  vat_paid: number | null;
  vat_refunded: number | null;
  employees: number | null;
  /** Left out by us: they would give away single people's pay. */
  pay_taxes_withheld?: boolean;
};

export const withheldNote =
  "IIN un VSAOI nav rādīti, ja vidējais darbinieku skaits ir mazāks par algas aplēses minimumu vai nav zināms: tie atklātu atsevišķu cilvēku algu.";

/** The annual figures, newest first; VAT is published by quarter only. */
export const annualTaxes = (taxes: Profile["taxes"]): TaxRow[] =>
  [...taxes]
    .sort((a, b) => b.year - a.year)
    .map((row) => ({
      ...row,
      period: String(row.year),
      vat_paid: null,
      vat_refunded: null,
    }));

type TaxColumn = {
  label: string;
  /** For a narrow screen, where the label stands beside each value. */
  short: string;
  /** What an abbreviation stands for. */
  title?: string;
  value: (row: TaxRow) => number | null;
  withheld?: (row: TaxRow) => boolean | undefined;
};

const paid: TaxColumn[] = [
  { label: "Nodokļi kopā", short: "Kopā", value: (row) => row.total_paid },
  {
    label: "IIN",
    short: "IIN",
    title: "Iedzīvotāju ienākuma nodoklis",
    value: (row) => row.personal_income_tax,
    withheld: (row) => row.pay_taxes_withheld,
  },
  {
    label: "VSAOI",
    short: "VSAOI",
    title: "Valsts sociālās apdrošināšanas obligātās iemaksas",
    value: (row) => row.social_insurance,
    withheld: (row) => row.pay_taxes_withheld,
  },
];
const vat: TaxColumn[] = [
  { label: "PVN iemaksa", short: "PVN iemaksa", value: (row) => row.vat_paid },
  {
    label: "PVN atmaksa",
    short: "PVN atmaksa",
    value: (row) => row.vat_refunded,
  },
];

/** The amounts to show; VAT only when some row states it. */
export const taxColumns = (rows: TaxRow[]) =>
  rows.some((row) => row.vat_paid !== null || row.vat_refunded !== null)
    ? [...paid, ...vat]
    : paid;
