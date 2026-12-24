import { date } from "./format.ts";

export type FundingCompany = { registration_number: string; name: string };
/**
 * An organisation the publisher identifies by registration number that our
 * company-register copy lacks: the identifier and name exactly as published,
 * never matched to a company profile.
 */
export type FundingSourceEntity = { identifier: string; name: string | null };
export type UnlinkedParticipant = FundingSourceEntity & { roles: string[] };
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
  /** Absent before the import that retains unlinked organisations. */
  recipient_source?: FundingSourceEntity | null;
  source_url: string;
  snapshot_at: string;
  roles?: string[];
};
export type FundingResults = {
  matched_company?: FundingCompany | null;
  unlinked_available?: boolean;
  matched_source_entity?: (FundingSourceEntity & { names: string[] }) | null;
  items: FundingProject[];
  total: number;
  limit: number;
  offset: number;
};
export type FundingDetail = FundingProject & {
  participants: (FundingCompany & { role: string })[];
  /** Null or absent: not imported yet (unknown), not an empty list. */
  unlinked_participants?: UnlinkedParticipant[] | null;
  unlinked_participants_total?: number | null;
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
      contractor_source?: FundingSourceEntity | null;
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
export const unlinkedExplanation =
  "Nav saistīts ar UR uzņēmumu reģistra kopiju; dati kā publicēti.";
export const unlinkedNote =
  "Iestādes un citas organizācijas ar avotā publicēto reģistrācijas numuru un nosaukumu. Pēc nosaukuma tās ar uzņēmumiem netiek sasaistītas.";
export function sourceEntityName(entity: FundingSourceEntity) {
  return entity.name?.trim() || "Nosaukums avotā nav norādīts";
}
export function roleLabels(roles: string[]) {
  return roles.map((role) => fundingRoles[role] || role).join(" · ");
}
/**
 * A project's organisations without a company-register link, or null while the
 * imported snapshot predates them: unknown, which is not the same as none.
 */
export function unlinkedParticipants(
  detail: Pick<
    FundingDetail,
    "unlinked_participants" | "unlinked_participants_total"
  >,
) {
  const items = detail.unlinked_participants;
  if (!Array.isArray(items)) return null;
  const total = Math.max(
    detail.unlinked_participants_total ?? items.length,
    items.length,
  );
  return { items, total, hidden: total - items.length };
}

type Contract = FundingDetail["contracts"]["items"][number];
/** When the contract's decision was published and by which procedure. */
export const contractDecision = ({ date: day, procedure }: Contract) =>
  [
    day ? `Lēmums publicēts ${date(day)}` : "Lēmuma datums nav norādīts",
    procedure,
  ]
    .filter(Boolean)
    .join(" · ");

/** Whose part in the project the search was about, and which part it was. */
export function matchedRoles(
  results: Pick<FundingResults, "matched_company" | "matched_source_entity">,
  project: Pick<FundingProject, "roles">,
) {
  if (!project.roles?.length) return null;
  const { matched_company: company, matched_source_entity: entity } = results;
  const name = company?.name ?? (entity && sourceEntityName(entity));
  return name ? { name, roles: roleLabels(project.roles) } : null;
}

/** Where companies apply for funding themselves; this site lists only granted projects. */
export const fundingCallsUrl =
  "https://www.cfla.gov.lv/lv/2021-2027-programmas";
