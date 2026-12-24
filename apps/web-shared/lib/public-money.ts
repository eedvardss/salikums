import { date } from "./format.ts";
import type { FundingDetail } from "./funding.ts";

export type MoneyParticipant = {
  registration_number: string;
  name: string;
  roles: string[];
};
export type MoneyTrail = {
  project_id: string;
  project_number: string;
  program_label: string;
  fund: string | null;
  start: string | null;
  end: string | null;
  agreement_signed_on: string | null;
  budget: {
    total_cost: number | null;
    eu_funding: number | null;
    currency: string;
  };
  payments: {
    total: number;
    amount: number | null;
    first: string | null;
    last: string | null;
    payee_identified: false;
  };
  contracts: { total: number; amounts_are_payments: false };
  participants: {
    items: MoneyParticipant[];
    total: number;
    limit: number;
    offset: number;
  };
  sources: {
    project: string;
    participants: string;
    payments: string;
    contracts: string;
  };
  snapshot_at: string;
  note: string;
};
export type ProjectIndicator = {
  id: string;
  project_id: string;
  project_number: string;
  label: string;
  kind: string | null;
  category: string | null;
  unit: string | null;
  planned: number | null;
  achieved: number | null;
  achieved_published: boolean;
  deadline_text: string | null;
  source_url: string;
  snapshot_at: string;
};
export type IndicatorPage = {
  available: boolean;
  items: ProjectIndicator[];
  total: number;
  limit: number;
  offset: number;
};

/** One entry per company with all its roles, from one row per company and role. */
export function companiesWithRoles(rows: FundingDetail["participants"]) {
  const companies = new Map<string, MoneyParticipant>();
  for (const { registration_number, name, role } of rows) {
    const company = companies.get(registration_number);
    if (!company)
      companies.set(registration_number, {
        registration_number,
        name,
        roles: [role],
      });
    else if (!company.roles.includes(role)) company.roles.push(role);
  }
  return [...companies.values()];
}

/** "02.01.2025.–03.02.2026.": when the published payments were made. */
export const paymentPeriod = (trail: MoneyTrail | null) =>
  trail?.payments.first && trail.payments.last
    ? `${date(trail.payments.first)}–${date(trail.payments.last)}`
    : null;
