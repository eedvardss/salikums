import { useFetched } from "@design/company-tab-ui";
import type { TenderMatches } from "../../lib/procurement";

/** Open tenders whose CPV codes match a company's own contracts and bids, best match first. */
export function useTenderMatches(company: string) {
  const { data, error, retry } = useFetched<TenderMatches>(
    `/api/v1/companies/${company}/tender-matches?limit=50`,
    "Atbilstošos konkursus neizdevās ielādēt.",
  );
  return {
    data,
    error,
    retry,
    /** Why nothing matches. */
    emptyText: data?.profile.length
      ? "Šobrīd nav atvērtu konkursu tajās CPV klasēs, kurās uzņēmums ir piedalījies."
      : "Uzņēmumam nav IUB līgumu vai EIS piedāvājumu ar CPV kodu, pēc kā meklēt.",
  };
}
