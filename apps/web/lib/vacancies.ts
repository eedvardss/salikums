import { number } from "./format.ts";

export type Vacancy = {
  id: string;
  record_number: string;
  title: string;
  category: string | null;
  salary_from: number | null;
  salary_to: number | null;
  /** The source has no unit column; amounts under 100 are treated as hourly. */
  salary_unit: "month" | "hour" | null;
  workload: string | null;
  schedule: string | null;
  hours_per_week: number | null;
  location: string | null;
  posted_on: string | null;
  updated_on: string | null;
  valid_until: string | null;
  url: string | null;
  first_seen_on: string;
  source: string;
};

export type VacancyMonth = {
  month: string;
  snapshot_on: string;
  open_vacancies: number;
};

export type VacancySource = {
  key: string;
  title: string;
  publisher: string;
  dataset_url: string;
  licence_id: string;
  source_modified_at: string | null;
  acquired_at: string;
  row_count: number;
};

export type CompanyVacancies = {
  available: boolean;
  registration_number: string;
  open_count: number;
  as_of?: string | null;
  items: Vacancy[];
  history: VacancyMonth[];
  sources: VacancySource[];
  notes: string[];
};

const unitLabel = { month: "€/mēn.", hour: "€/st." } as const;

/** "820–990 €/mēn.", "4,76 €/st." or an empty string when no pay is stated. */
export function vacancySalary(
  item: Pick<Vacancy, "salary_from" | "salary_to" | "salary_unit">,
): string {
  const { salary_from: from, salary_to: to, salary_unit: unit } = item;
  const low = from ?? to;
  const high = to ?? from;
  if (low == null || high == null || !unit) return "";
  const digits = unit === "hour" ? 2 : 0;
  const range =
    low === high
      ? number(low, digits)
      : `${number(low, digits)}–${number(high, digits)}`;
  return `${range} ${unitLabel[unit]}`;
}

/** Lowest and highest monthly pay over all open vacancies, as one range. */
export function salarySpan(items: readonly Vacancy[]): string {
  const monthly = items.filter((item) => item.salary_unit === "month");
  const lows = monthly.flatMap(
    (item) => item.salary_from ?? item.salary_to ?? [],
  );
  const highs = monthly.flatMap(
    (item) => item.salary_to ?? item.salary_from ?? [],
  );
  if (!lows.length) return "";
  const low = Math.min(...lows);
  const high = Math.max(...highs);
  return `${low === high ? number(low) : `${number(low)}–${number(high)}`} €/mēn.`;
}

const months = [
  "janv.",
  "febr.",
  "marts",
  "apr.",
  "maijs",
  "jūn.",
  "jūl.",
  "aug.",
  "sept.",
  "okt.",
  "nov.",
  "dec.",
];

/** "2026-10" -> "okt. 2026". */
export function monthLabel(month: string): string {
  const match = /^(\d{4})-(\d{2})$/.exec(month);
  return match ? `${months[Number(match[2]) - 1]} ${match[1]}` : month;
}

/** Workload and schedule as one line, e.g. "Pilna slodze · Summētais darba laiks · 40 st./ned.". */
export function vacancyTerms(item: Vacancy): string {
  const workload =
    item.workload === "Viena vesela slodze" ? "Pilna slodze" : item.workload;
  return [
    workload,
    item.schedule,
    item.hours_per_week ? `${number(item.hours_per_week)} st./ned.` : null,
  ]
    .filter(Boolean)
    .join(" · ");
}

/** The history chart needs at least two months to say anything about a trend. */
export const hasTrend = (history: readonly VacancyMonth[]) =>
  history.length >= 2;
