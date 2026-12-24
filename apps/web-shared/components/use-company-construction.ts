import type { Construction } from "../lib/procurement-extras";
import { useFetched } from "./use-fetched";

/** The company's entry in the construction-merchant register (BIS). */
export const useCompanyConstruction = (company: string) =>
  useFetched<Construction>(
    `/api/v1/companies/${company}/construction`,
    "Būvkomersanta datus neizdevās ielādēt.",
  );
