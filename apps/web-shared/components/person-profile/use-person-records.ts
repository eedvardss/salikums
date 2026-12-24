import type { DataPage, ProfessionalMatch } from "../../lib/professional";
import type { PersonOverview } from "../../lib/types";
import { useMoreRows } from "../use-more-rows";

/** The person's API address. */
export const personApiUrl = (reference: string) =>
  `/api/v1/people/${encodeURIComponent(reference)}`;

/** The companies and roles linked to the person. */
export const usePersonCompanies = (data: PersonOverview) =>
  useMoreRows({
    initial: {
      items: data.associations,
      total: data.company_count,
      offset: data.offset,
    },
    url: (offset) =>
      `${personApiUrl(data.reference)}?limit=${data.limit}&offset=${offset}`,
    pageOf: (next: PersonOverview) => ({
      items: next.associations,
      total: next.company_count,
    }),
    itemKey: (entry) => entry.company.registration_number,
    errorMessage: "Neizdevās ielādēt pārējos uzņēmumus. Mēģini vēlreiz.",
  });

/** People of the same name who could not be tied to this person's roles. */
export const usePersonCandidates = (data: PersonOverview) =>
  useMoreRows({
    initial: data.candidates,
    url: (offset) =>
      `${personApiUrl(data.reference)}?limit=1&candidate_offset=${offset}`,
    pageOf: (next: PersonOverview) => next.candidates,
    itemKey: (candidate) => candidate.reference,
    errorMessage: "Neizdevās ielādēt sakritības. Mēģini vēlreiz.",
  });

/** Licence records of someone with the same name in the same company. */
export const useProfessionalMatches = (
  reference: string,
  initial: DataPage<ProfessionalMatch>,
) =>
  useMoreRows({
    initial,
    url: (offset) =>
      `${personApiUrl(reference)}/professional-matches?offset=${offset}`,
    pageOf: (page: DataPage<ProfessionalMatch>) => page,
    itemKey: (item) => item.reference,
    errorMessage: "Neizdevās ielādēt ierakstus.",
  });
