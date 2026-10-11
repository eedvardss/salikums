export type ProcurementCompany = { registration_number: string; name: string };
export type ProcurementOccurrence = {
  id: string;
  history_reference: string;
  role: "buyer" | "supplier";
  company: ProcurementCompany;
  buyer: ProcurementCompany | null;
  supplier: ProcurementCompany | null;
  title: string | null;
  procurement_identifier: string | null;
  procurement_id: string | null;
  lot_number: string | null;
  lot_title: string | null;
  document_id: string | null;
  related_document_id: string | null;
  document_kind: string | null;
  signed_on: string | null;
  published_on: string | null;
  starts_on: string | null;
  ends_on: string | null;
  amount: number | null;
  currency: string | null;
  initial_amount: number | null;
  initial_currency: string | null;
  source_id: string;
  source_file: string | null;
  source_url: string;
  iub_url: string | null;
};
export type ContractEvent = Omit<
  ProcurementOccurrence,
  "history_reference" | "role" | "company" | "source_id" | "source_file"
> & {
  source_occurrences: Pick<
    ProcurementOccurrence,
    "id" | "role" | "company" | "source_id" | "source_file" | "source_url"
  >[];
};
export type ContractHistory = {
  reference: string;
  anchor: ProcurementOccurrence;
  events: ContractEvent[];
  document_count: number;
  state_count: number;
  source_occurrence_count: number;
  truncated: boolean;
  warnings: string[];
  coverage_note: string;
  snapshot_at: string | null;
  source_url: string;
};

export type TenderValue = {
  kind: "estimated" | "range" | "lots_sum";
  amount: number | null;
  min: number | null;
  max: number | null;
  currency: string | null;
};
export type TenderBuyer = {
  registration_number: string;
  name: string | null;
  /** The buyer is in the UR company copy, so its page exists. */
  linked: boolean;
};
export type OpenTender = {
  id: string;
  source: "eis" | "iub";
  title: string;
  reference: string | null;
  buyer: TenderBuyer;
  cpv: { code: string; label: string | null } | null;
  cpv_additional: { code: string; label: string | null }[];
  subject_type: string | null;
  procedure: string | null;
  legal_framework: string | null;
  published_on: string | null;
  deadline_at: string;
  /** Deadline date and time in Europe/Riga. */
  deadline_date: string;
  deadline_time: string;
  days_left: number;
  deadline_changed_on: string | null;
  lot_count: number | null;
  value: TenderValue | null;
  eis_url: string | null;
  iub_url: string | null;
};
export type ProcurementSource = {
  key: string;
  title: string;
  publisher: string;
  dataset_url: string;
  licence: string;
  source_modified_at: string | null;
  acquired_at: string;
};
export type TenderResults = {
  available: boolean;
  items: OpenTender[];
  total: number;
  limit: number;
  offset: number;
  has_more?: boolean;
  as_of?: string;
  buyer?: ProcurementCompany | null;
  cpv_options: { value: string; label: string | null; total: number }[];
  sources: ProcurementSource[];
  coverage_note: string;
};
export type ProcurementActivity = {
  available: boolean;
  registration_number: string;
  as_of?: string;
  open_tenders?: { total: number; items: OpenTender[] };
  competition?: {
    lots: number;
    with_offers: number;
    no_offers: number;
    single_offer: number;
    from_iub: number;
    first_year: number;
    last_year: number;
    average_offers: number | null;
    single_offer_share: number | null;
  } | null;
  bidding?: {
    procurements: number;
    lots: number;
    won_procurements: number;
    won_lots: number;
    first_year: number | null;
    last_year: number | null;
    co_bidders: {
      company: ProcurementCompany;
      shared_procurements: number;
    }[];
    buyers: { buyer: TenderBuyer; procurements: number; won: number }[];
    recent: {
      procurement_id: string;
      title: string | null;
      reference: string | null;
      buyer: TenderBuyer | null;
      opened_on: string | null;
      year: number | null;
      lots: number;
      won_lots: number;
      eis_url: string;
    }[];
  } | null;
  sources?: ProcurementSource[];
  notes?: { tenders: string; bidding: string; competition: string };
};

/** "Šodien", "Rīt", "21 diena", "6 dienas" until the Riga deadline date. */
export function countdown(daysLeft: number) {
  if (daysLeft <= 0) return "Šodien";
  if (daysLeft === 1) return "Rīt";
  const unit =
    daysLeft % 10 === 1 && daysLeft % 100 !== 11 ? "diena" : "dienas";
  return `${daysLeft} ${unit}`;
}

const amountText = (value: number, currency: string | null) =>
  `${new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 2 }).format(value)}${currency ? ` ${currency}` : ""}`;

/** The published planned value; null when the source gives none. */
export function tenderValue(value: TenderValue | null) {
  if (!value) return null;
  if (value.kind === "range") {
    const { min, max, currency } = value;
    if (min != null && max != null)
      return {
        label: "Līgumcenas diapazons",
        text: `${amountText(min, null)}–${amountText(max, currency)}`,
      };
    const bound = min ?? max;
    if (bound == null) return null;
    return {
      label: "Līgumcenas diapazons",
      text: `${min != null ? "no" : "līdz"} ${amountText(bound, currency)}`,
    };
  }
  if (value.amount == null) return null;
  return {
    label:
      value.kind === "lots_sum"
        ? "Daļu paredzamās līgumcenas kopā"
        : "Paredzamā līgumcena",
    text: amountText(value.amount, value.currency),
  };
}

/** CPV label first; the code alone only when the source gives no label. */
export const cpvText = (cpv: { code: string; label: string | null }) =>
  cpv.label ? `${cpv.label} (${cpv.code})` : `CPV ${cpv.code}`;

/** Share as a Latvian percentage, e.g. 0.285 → "28,5 %". */
export const percent = (share: number) =>
  `${new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 }).format(share * 100)} %`;

/** Why an open tender matches a company: the CPV class or category it shares with the company's history. */
export type TenderMatch = {
  level: "kategorija" | "klase";
  code: string;
  label: string | null;
  procurements: number;
  won: number;
};

export type TenderMatches = {
  available: boolean;
  company?: { registration_number: string; name: string | null };
  items: (OpenTender & { match: TenderMatch })[];
  total: number;
  profile: {
    code: string;
    label: string | null;
    procurements: number;
    won: number;
  }[];
  as_of?: string;
  sources?: {
    key: string;
    title: string;
    publisher: string;
    licence: string;
    dataset_url: string;
    acquired_at: string;
  }[];
  note: string;
};

/** "Iepriekš: Elektrība (CPV 09310) · 179 iepirkumi, 12 uzvarēti" */
export function matchReason(match: TenderMatch) {
  const what = match.label
    ? `${match.label} (CPV ${match.code})`
    : `CPV ${match.code}`;
  const won = match.won ? `, uzvarēti ${match.won}` : "";
  return `Iepriekš: ${what} · ${match.procurements} ${match.procurements === 1 ? "iepirkums" : "iepirkumi"}${won}`;
}
