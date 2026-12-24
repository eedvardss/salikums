import type { Profile } from "@shared/lib/types";
import { useCompanyProfile } from "@shared/components/company-profile/use-company-profile";
import { useCompanySignals } from "@shared/components/use-company-signals";
import { useRecordCompanyView } from "@shared/components/use-recent-companies";
import { splitCompanyTitle } from "@shared/lib/company-title";
import { companyInsightName } from "@shared/lib/financial-insights";
import { wageForYear } from "@shared/lib/wages";

/** Everything the page shows about the company; `openTopic` opens it in the middle pane. */
export function useOverview(data: Profile, openTopic: (key: string) => void) {
  const { company } = data;
  const name = companyInsightName(company);
  useRecordCompanyView(company.registration_number, name);
  const profile = useCompanyProfile(data, openTopic);
  const { selected, previous, series } = profile.selection;
  const { altman, signals } = useCompanySignals(data, selected);
  return {
    ...profile,
    data,
    company,
    id: company.registration_number,
    name,
    form: splitCompanyTitle(company.name).form,
    selected,
    previous,
    /** Newest first. */
    series,
    altman,
    signals,
    wage: wageForYear(profile.wages, selected?.year),
    openTopic,
  };
}

export type Overview = ReturnType<typeof useOverview>;
