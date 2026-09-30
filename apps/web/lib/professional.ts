export const professionalKinds = {
  livestock_specialist: "Lopkopības speciālists",
  responsible_accountant: "Atbildīgais grāmatvedis",
  auditor: "Zvērināts revidents",
  surveyor: "Sertificēts mērnieks",
  construction_specialist: "Būvspeciālists",
  construction_inspector: "Būvinspektors",
  energy_expert: "Ēku energoefektivitātes eksperts",
};
export type ProfessionalSource = {
  source_url: string;
  source_updated_at: string | null;
  acquired_at: string;
};
export type ProfessionalSummary = ProfessionalSource & {
  reference: string;
  kind: keyof typeof professionalKinds;
  source_id: string;
  name: string;
  status: string | null;
  issued_on: string | null;
  ended_on: string | null;
};
export type DataPage<T> = {
  items: T[];
  total: number;
  limit: number;
  offset: number;
};
export type ProfessionalMatch = ProfessionalSummary & {
  match_status: "candidate";
  evidence: ("exact_name" | "shared_company")[];
  shared_company_count: number;
  companies: { registration_number: string; name: string }[];
};
export type ProfessionalOverview = {
  profile: ProfessionalSummary;
  credentials: DataPage<
    ProfessionalSource & {
      id: string;
      scope_number: string | null;
      scope: string | null;
      status: string | null;
      issued_on: string | null;
      issuer_name: string | null;
      issuer_registration_number: string | null;
      certificate_status: string | null;
      certificate_issued_on: string | null;
      valid_until: string | null;
    }
  >;
  affiliations: DataPage<
    ProfessionalSource & {
      id: string;
      employer_name: string;
      employer_country: string | null;
      employer_registration_number: string | null;
      company_registration_number: string | null;
      company_available: boolean;
      scope_number: string | null;
      scope: string | null;
      started_on: string | null;
      ended_on: string | null;
    }
  >;
  status_history: DataPage<
    ProfessionalSource & {
      id: string;
      kind: string;
      scope_number: string | null;
      scope: string | null;
      status: string | null;
      changed_on: string | null;
      decision_on: string | null;
    }
  >;
};

export function professionalIdLabel(kind: keyof typeof professionalKinds) {
  if (kind === "construction_inspector") return "Reģistrācijas Nr.";
  if (kind === "surveyor") return "Reģistra ieraksts";
  if (kind === "responsible_accountant") return "Pakalpojuma sniedzējs";
  return "Sertifikāts";
}
