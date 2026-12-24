/** EU funding as a whole (/projects): programmes, years and recipients. */
import { fundingPrograms } from "./funding.ts";

export type FundingOverviewData = {
  available: boolean;
  eu_funding: number;
  programs: {
    program: string;
    label: string;
    projects: number;
    finished: number;
    eu_funding: number;
    total_cost: number;
    payments: number;
    with_payments: number;
    funds: { fund: string; projects: number; eu_funding: number }[];
  }[];
  years: {
    year: number;
    projects: number;
    eu_funding: number;
    programs?: Record<string, number>;
  }[];
  recipients: {
    registration_number: string;
    name: string;
    projects: number;
    eu_funding: number;
    share: number | null;
  }[];
  note: string;
};
export type FundingProgramme = FundingOverviewData["programs"][number];
export type AgreementYear = FundingOverviewData["years"][number];
export type FundingRecipient = FundingOverviewData["recipients"][number];

/** All projects of the programmes, and how many of them are finished. */
export const projectTotals = (programs: FundingProgramme[]) => ({
  projects: programs.reduce((sum, { projects }) => sum + projects, 0),
  finished: programs.reduce((sum, { finished }) => sum + finished, 0),
});

/** The programmes as filter choices; counts are null while unknown. */
export const programmeChoices = (overview: FundingOverviewData | null) =>
  fundingPrograms.map(({ value, label }) => ({
    value,
    label: value === "all" || value === "af" ? label : `ES fondi ${label}`,
    count: projectCount(overview, value),
  }));

function projectCount(overview: FundingOverviewData | null, program: string) {
  if (!overview) return null;
  const { programs } = overview;
  if (program === "all") return projectTotals(programs).projects;
  return programs.find((item) => item.program === program)?.projects ?? null;
}
