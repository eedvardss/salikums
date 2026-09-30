export type FundingCompany = { registration_number: string; name: string };
export type FundingProject = {
  id: string;
  number: string;
  name: string;
  program: string;
  program_label: string;
  status: string | null;
  start: string | null;
  end: string | null;
  updated_at: string | null;
  source_updated_at: string | null;
  total_cost: number | null;
  eu_funding: number | null;
  payments_total: number | null;
  payment_count: number;
  last_payment_at: string | null;
  currency: string;
  fund: string | null;
  description: string | null;
  recipient: FundingCompany | null;
  source_url: string;
  snapshot_at: string;
  roles?: string[];
};
export type FundingResults = {
  matched_company?: FundingCompany | null;
  items: FundingProject[];
  total: number;
  limit: number;
  offset: number;
};
export type FundingDetail = FundingProject & {
  participants: (FundingCompany & { role: string })[];
  payments: {
    items: { date: string | null; amount: number | null }[];
    total: number;
  };
  contracts: {
    items: {
      reference: string | null;
      procedure: string | null;
      date: string | null;
      amount: number | null;
      amount_scope: string;
      contractor: FundingCompany | null;
    }[];
    total: number;
  };
  limit: number;
  offset: number;
};
export const fundingRoles: Record<string, string> = {
  recipient: "Saņēmējs",
  partner: "Partneris",
  contractor: "Izpildītājs",
};
export const fundingPrograms = [
  { value: "all", label: "Visas programmas" },
  { value: "2127", label: "2021–2027" },
  { value: "1420", label: "2014–2020" },
  { value: "af", label: "Atveseļošanas fonds" },
];
