import { useState } from "react";
import type { Profile } from "@shared/lib/types";
import { useReportSelection } from "@shared/components/company-profile/use-report-selection";
import { useCompanySignals } from "@shared/components/use-company-signals";
import { useRecordCompanyView } from "@shared/components/use-recent-companies";
import { companyFacts } from "@shared/lib/company-facts";
import { splitCompanyTitle } from "@shared/lib/company-title";
import { isCalendarYearEurReport } from "@shared/lib/financial";
import { companyInsightName } from "@shared/lib/financial-insights";
import { currentMinWage, registerHighlights } from "@shared/lib/register-facts";
import { wageForYear, type Wages } from "@shared/lib/wages";

const noWages: Wages = { latest: null, history: [] };

/**
 * Everything the page shows about the company, ready to lay out.
 * `openTopic` brings a topic's records into the middle pane.
 */
export function useOverview(data: Profile, openTopic: (key: string) => void) {
  const { company, vat } = data;
  const name = companyInsightName(company);
  useRecordCompanyView(company.registration_number, name);
  const selection = useReportSelection(data.financials);
  const { selected, previous, series } = selection;
  const { altman, signals } = useCompanySignals(data, selected);
  const wages = data.wages ?? noWages;
  // The report preselected in the full statement.
  const [reportFocus, setReportFocus] = useState<string>();
  return {
    data,
    company,
    id: company.registration_number,
    name,
    form: splitCompanyTitle(company.name).form,
    facts: companyFacts(company, vat),
    selection,
    selected,
    previous,
    /** Newest first. */
    series,
    altman,
    signals,
    registerFlags: registerHighlights(data.register_facts),
    wages,
    wage: wageForYear(wages, selected?.year),
    minWage: currentMinWage(data.register_facts?.items ?? []),
    /** Has an industry and a report that others in it can be compared with. */
    comparable:
      Boolean(company.industry) &&
      data.financials.some(isCalendarYearEurReport),
    openTopic,
    reportFocus,
    openReport(reportId: string) {
      setReportFocus(reportId);
      openTopic("reports");
    },
  };
}

export type Overview = ReturnType<typeof useOverview>;
