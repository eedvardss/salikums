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
  /** Riga date the countdowns are counted from. */
  today?: string;
  /** Open tenders per deadline day, every filter applied except the deadline one. */
  days?: { date: string; total: number }[];
  due_counts?: Record<TenderDue, number>;
  value_counts?: Record<"published" | "1m", number>;
  /** Tenders with an exact published estimate, and their sum (ranges excluded). */
  priced?: number;
  priced_amount?: number;
  sources: ProcurementSource[];
  coverage_note: string;
};
export type TenderDue = "1" | "7" | "14" | "later";
export const tenderDueLabels: Record<TenderDue, string> = {
  "1": "Šodien vai rīt",
  "7": "2–7 dienās",
  "14": "8–14 dienās",
  later: "Vēlāk",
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

type ContractRow = Record<string, unknown>;

const text = (value: unknown) =>
  typeof value === "string" ? value.trim() : "";
const amountOf = (value: unknown) => {
  const raw = text(value).replace(/\s/g, "").replace(",", ".");
  return /^-?\d+(?:\.\d+)?$/.test(raw) ? Number(raw) : null;
};
/** "31.01.2025" or "2025-01-31" as a sortable key; unknown dates sort first. */
const dateKey = (value: unknown) => {
  const raw = text(value);
  const lv = raw.match(/^(\d{2})\.(\d{2})\.(\d{4})/);
  if (lv) return `${lv[3]}${lv[2]}${lv[1]}`;
  const iso = raw.match(/^(\d{4})-(\d{2})-(\d{2})/);
  return iso ? `${iso[1]}${iso[2]}${iso[3]}` : "";
};

/**
 * Contracts in EIS contract documents: a contract and its amendments share the original contract ID,
 * so each contract counts once, at the current value of its latest document. Only EUR amounts are summed.
 */
export function contractFigures(rows: ContractRow[]) {
  const latest = new Map<string, ContractRow>();
  for (const row of rows) {
    const key =
      text(row.Saistita_liguma_ID) ||
      text(row.Noslegta_liguma_dok_ID) ||
      `row-${latest.size}`;
    const current = latest.get(key);
    const when =
      dateKey(row.Liguma_dok_noslegsanas_datums) ||
      dateKey(row.Liguma_dok_publicesanas_datums);
    const before = current
      ? dateKey(current.Liguma_dok_noslegsanas_datums) ||
        dateKey(current.Liguma_dok_publicesanas_datums)
      : "";
    if (!current || when >= before) latest.set(key, row);
  }
  let sum = 0;
  let priced = 0;
  for (const row of latest.values()) {
    const currency =
      text(row.Aktuala_liguma_summas_valuta) ||
      text(row.Sakotneja_liguma_summas_valuta);
    const amount =
      amountOf(row.Aktuala_liguma_summa) ??
      amountOf(row.Sakotneja_liguma_summa);
    if (amount === null || (currency && currency !== "EUR")) continue;
    sum += amount;
    priced += 1;
  }
  return { count: latest.size, documents: rows.length, sum, priced };
}

/** The buyer and supplier of a contract document, whichever side the row was found from. */
export function contractParties(item: ProcurementOccurrence) {
  return {
    buyer: item.role === "buyer" ? item.company : item.buyer,
    supplier: item.role === "supplier" ? item.company : item.supplier,
  };
}

/**
 * EIS publishes one row per party, so a document whose buyer and supplier are
 * both registered companies arrives twice in a row. Show it once.
 */
export function mergeDocumentRows(items: ProcurementOccurrence[]) {
  const merged: ProcurementOccurrence[] = [];
  for (const item of items) {
    const last = merged[merged.length - 1];
    if (
      last &&
      item.document_id &&
      last.document_id === item.document_id &&
      last.role !== item.role &&
      last.amount === item.amount
    ) {
      const a = contractParties(last);
      const b = contractParties(item);
      merged[merged.length - 1] = {
        ...last,
        buyer: a.buyer || b.buyer,
        supplier: a.supplier || b.supplier,
      };
      continue;
    }
    merged.push(item);
  }
  return merged;
}
