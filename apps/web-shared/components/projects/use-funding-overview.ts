import { useFetched } from "@design/company-tab-ui";
import type { FundingOverviewData } from "../../lib/funding-overview";

/** EU funding as a whole: programmes, agreement years and the largest recipients. */
export const useFundingOverview = () =>
  useFetched<FundingOverviewData>(
    "/api/v1/funding/overview",
    "Projektu pārskatu neizdevās ielādēt.",
  );
