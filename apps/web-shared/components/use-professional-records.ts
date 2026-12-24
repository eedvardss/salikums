import type { ProfessionalOverview } from "../lib/professional";
import { useMoreRows } from "./use-more-rows";

/** A register entry's qualifications, employers and past statuses. */
export function useProfessionalRecords(data: ProfessionalOverview) {
  const pageUrl = (parameter: string) => (offset: number) =>
    `/api/v1/professionals/${encodeURIComponent(data.profile.reference)}?limit=20&${parameter}=${offset}`;
  const errorMessage = "Neizdevās ielādēt ierakstus.";
  const credentials = useMoreRows({
    initial: data.credentials,
    url: pageUrl("credential_offset"),
    pageOf: (next: ProfessionalOverview) => next.credentials,
    itemKey: (item) => item.id,
    errorMessage,
  });
  const affiliations = useMoreRows({
    initial: data.affiliations,
    url: pageUrl("affiliation_offset"),
    pageOf: (next: ProfessionalOverview) => next.affiliations,
    itemKey: (item) => item.id,
    errorMessage,
  });
  const history = useMoreRows({
    initial: data.status_history,
    url: pageUrl("history_offset"),
    pageOf: (next: ProfessionalOverview) => next.status_history,
    itemKey: (item) => item.id,
    errorMessage,
  });
  return { credentials, affiliations, history };
}

export type ProfessionalRecords = ReturnType<typeof useProfessionalRecords>;
