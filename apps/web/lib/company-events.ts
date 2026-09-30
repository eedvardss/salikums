export type SourceEvent = {
  id: string;
  kind: string;
  label: string;
  title: string | null;
  date: string;
  source_url: string;
  snapshot_at: string;
  project_id: string | null;
  roles: string[];
};
export type EventReport = {
  id: string;
  year: number;
  period_start: string;
  period_end: string;
  type: string;
  currency: string;
};
export type BeforeAfter = {
  company_number: string;
  mode: "source_event" | "reference_year" | "awaiting_reference_year";
  event: SourceEvent | null;
  reference_year: number | null;
  split_on: string | null;
  comparison: {
    before: EventReport;
    after: EventReport;
    metrics: {
      key: string;
      label: string;
      before: number | null;
      after: number | null;
      delta: number | null;
      change_percent: number | null;
      unit: string;
    }[];
    source_url: string;
    years_apart: number;
  } | null;
  events: SourceEvent[];
  reference_years: number[];
  event_menu_limit: number;
  events_truncated: boolean;
  candidate_limit_reached: boolean;
  report_type: string;
  currency: string;
  note: string;
  unavailable_reason: string | null;
  snapshot_at: string | null;
};
