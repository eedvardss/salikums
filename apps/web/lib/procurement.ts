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
