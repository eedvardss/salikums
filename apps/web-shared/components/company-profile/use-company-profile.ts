import { useState } from "react";
import type { Profile } from "../../lib/types";
import { companyFacts } from "../../lib/company-facts";
import { isCalendarYearEurReport } from "../../lib/financial";
import { currentMinWage, registerHighlights } from "../../lib/register-facts";
import type { Wages } from "../../lib/wages";
import { useReportSelection } from "./use-report-selection";

const noWages: Wages = { latest: null, history: [] };

/**
 * What a company's page shows above its topics, ready to lay out.
 * `openTopic` brings a topic's records into view.
 */
export function useCompanyProfile(
  data: Profile,
  openTopic: (key: string) => void,
) {
  const { company, vat, financials, register_facts: registerFacts } = data;
  // The report preselected in the full statement.
  const [reportFocus, setReportFocus] = useState<string>();
  return {
    facts: companyFacts(company, vat),
    selection: useReportSelection(financials),
    registerFlags: registerHighlights(registerFacts),
    wages: data.wages ?? noWages,
    minWage: currentMinWage(registerFacts?.items ?? []),
    /** Has an industry and a report that others in it can be compared with. */
    comparable:
      Boolean(company.industry) && financials.some(isCalendarYearEurReport),
    reportFocus,
    openReport(reportId: string) {
      setReportFocus(reportId);
      openTopic("reports");
    },
  };
}
