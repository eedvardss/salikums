import { date } from "./format.ts";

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

type Profile = ProfessionalOverview["profile"];
type Credential = ProfessionalOverview["credentials"]["items"][number];
type Affiliation = ProfessionalOverview["affiliations"]["items"][number];

/** "Izsniegts 01.02.2020.–01.02.2025."; empty without a date. */
export function issuedText(profile: Profile) {
  if (!profile.issued_on) return "";
  const action =
    profile.kind === "construction_inspector" ? "Reģistrēts" : "Izsniegts";
  const end = profile.ended_on ? `–${date(profile.ended_on)}` : "";
  return `${action} ${date(profile.issued_on)}${end}`;
}

/** Status, certificate number and dates of one qualification. */
export const credentialFacts = (item: Credential, profile: Profile) =>
  [
    item.status,
    !profile.status &&
      item.certificate_status &&
      `Sertifikāts: ${item.certificate_status}`,
    item.scope_number &&
      profile.kind === "surveyor" &&
      `Sertifikāts ${item.scope_number}`,
    item.issued_on && date(item.issued_on),
    item.valid_until && `Derīgs līdz ${date(item.valid_until)}`,
  ].filter((fact): fact is string => Boolean(fact));

/** The employer's number, unless it is the profile's own, and foreign country. */
export function employerFacts(item: Affiliation, profile: Profile) {
  const ownNumber =
    profile.kind === "responsible_accountant" &&
    item.employer_registration_number === profile.source_id;
  return [
    !ownNumber && item.employer_registration_number,
    item.employer_country !== "LV" && item.employer_country,
  ].filter((fact): fact is string => Boolean(fact));
}

export function employmentPeriod({
  started_on: start,
  ended_on: end,
}: Pick<Affiliation, "started_on" | "ended_on">) {
  if (start && end) return `${date(start)}–${date(end)}`;
  if (start) return `No ${date(start)}`;
  return end ? `Līdz ${date(end)}` : "";
}

/** A record's dataset page on the open-data portal, without the single file. */
export const registerPage = (record: ProfessionalSource) =>
  record.source_url.split("/resource/")[0];

/** Each source file once, labelled by the first section that uses it. */
export function professionalSources({
  profile,
  credentials,
  affiliations,
  history,
}: {
  profile: ProfessionalSource;
  credentials: readonly ProfessionalSource[];
  affiliations: readonly ProfessionalSource[];
  history: readonly ProfessionalSource[];
}) {
  const sections: [string, readonly ProfessionalSource[]][] = [
    ["Reģistrs un kvalifikācija", [profile, ...credentials]],
    ["Profesionālā darbība", affiliations],
    ["Statusa vēsture", history],
  ];
  const sources = new Map<
    string,
    { source: ProfessionalSource; label: string }
  >();
  for (const [label, records] of sections)
    for (const source of records)
      if (!sources.has(source.source_url))
        sources.set(source.source_url, { source, label });
  return [...sources.values()];
}

/** When the source file was copied and when its publisher last updated it. */
export const sourceCopyText = (source: ProfessionalSource) =>
  `Kopija iegūta ${date(source.acquired_at)}${
    source.source_updated_at
      ? ` · atjaunota ${date(source.source_updated_at)}`
      : ""
  }`;

export const professionalScopeText =
  "Pārskats attiecas uz šo profesionālā reģistra ierakstu. Vienāda vārda personas un dažādi sertifikāti netiek automātiski apvienoti.";
