import type { Company, Profile } from "./types";
import { date } from "./format.ts";

/** One copyable register detail as [label, value]; a missing value shows as a dash. */
export type CompanyFact = [string, string | null | undefined];

/**
 * The company's register details ("Rekvizīti") in display order. VAT lines appear only
 * for a VAT payer; termination and closing dates only when the register states them.
 */
export function companyFacts(
  company: Company,
  vat: Profile["vat"],
): CompanyFact[] {
  return [
    ["Pilns nosaukums", company.name],
    ["Reģistrācijas numurs", company.registration_number],
    ...(vat
      ? ([
          ["PVN numurs", vat.number],
          ["PVN reģistrēts", date(vat.registered_on)],
          ...(vat.excluded_on ? [["PVN izslēgts", date(vat.excluded_on)]] : []),
        ] as [string, string][])
      : []),
    ["Juridiskā forma", company.legal_form],
    ["Reģistrēts", date(company.registered_on)],
    ["Juridiskā adrese", company.address],
    ["Reģistrs", company.register],
    ["SEPA identifikators", company.sepa],
    ...(company.terminated_on
      ? ([["Darbība izbeigta", date(company.terminated_on)]] as [
          string,
          string,
        ][])
      : []),
    ...(company.closed_on && /^\d{4}-\d{2}-\d{2}/.test(company.closed_on)
      ? ([["Slēgts", date(company.closed_on)]] as [string, string][])
      : []),
  ];
}

/** The details as plain text lines for the clipboard. */
export const factsText = (facts: CompanyFact[]) =>
  facts.map(([k, v]) => `${k}: ${v || "—"}`).join("\n");
