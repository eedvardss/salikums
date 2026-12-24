import { number } from "./format.ts";

export type Vacancy = {
  id: string;
  record_number: string;
  title: string;
  category: string | null;
  salary_from: number | null;
  salary_to: number | null;
  /** NVA's open data has no unit column; amounts under 100 are treated as hourly. */
  salary_unit: "month" | "hour" | null;
  /** Only when the portal says so. */
  salary_basis: "gross" | "net" | null;
  workload: string | null;
  schedule: string | null;
  hours_per_week: number | null;
  remote: "remote" | "hybrid" | null;
  location: string | null;
  posted_on: string | null;
  updated_on: string | null;
  valid_until: string | null;
  url: string | null;
  first_seen_on: string;
  /** Data source: "nva:vacancies" (open data file) or "csp:vacancies". */
  source: string;
  /** Portal the ad was published on. */
  portal: string;
  /** How the employer was found: 1 registration number, 2/3 name, 4 ad text; null for the NVA open data. */
  link_method: number | null;
  /** Staffing agency that posted the ad for this client (company number, when known). */
  via_agency: string | null;
  /** Agency name as posted, set together with via_agency. */
  via_label: string | null;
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
  licence_url?: string;
  attribution?: string;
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
  /** Ads this agency posted for clients it could not name; not part of its hiring. */
  intermediated: { count: number; items: Vacancy[] };
  history: VacancyMonth[];
  sources: VacancySource[];
  notes: string[];
};

const unitLabel = { month: "€/mēn.", hour: "€/st." } as const;

const basisLabel = { gross: "bruto", net: "neto" } as const;

/** "820–990 €/mēn.", "no 1700 €/mēn.", "4,76 €/st. neto" or an empty string when no pay is stated. */
export function vacancySalary(
  item: Pick<Vacancy, "salary_from" | "salary_to" | "salary_unit"> &
    Partial<Pick<Vacancy, "salary_basis">>,
): string {
  const { salary_from: from, salary_to: to, salary_unit: unit } = item;
  if ((from == null && to == null) || !unit) return "";
  const digits = unit === "hour" ? 2 : 0;
  const amount = (value: number) => number(value, digits);
  const range =
    from == null
      ? `līdz ${amount(to as number)}`
      : to == null
        ? `no ${amount(from)}`
        : from === to
          ? amount(from)
          : `${amount(from)}–${amount(to)}`;
  const basis = item.salary_basis ? ` ${basisLabel[item.salary_basis]}` : "";
  return `${range} ${unitLabel[unit]}${basis}`;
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

const portals: Record<string, string> = {
  "nva.gov.lv": "NVA",
  "cv.lv": "CV.lv",
  "visidarbi.lv": "Visidarbi.lv",
  "ss.lv": "SS.lv",
};

/** The portal a vacancy was published on, as shown in the list. */
export const portalLabel = (portal: string) => portals[portal] ?? portal;

const linkLabels: Record<number, string> = {
  1: "pēc reģistrācijas numura",
  2: "pēc nosaukuma",
  3: "pēc nosaukuma",
  4: "pēc sludinājuma teksta",
};

/** How the ad was tied to its employer: "caur CV-Online Recruitment", "pēc nosaukuma", ...; empty for official data. */
export function linkLabel(
  item: Pick<Vacancy, "link_method" | "via_label">,
): string {
  if (item.via_label) return `caur ${item.via_label}`;
  return item.link_method == null ? "" : (linkLabels[item.link_method] ?? "");
}

/** NVA writes professions in capitals; show them as a sentence. */
export function vacancyTitle(title: string): string {
  if (title !== title.toUpperCase() || !/\p{L}/u.test(title)) return title;
  const keep = new Set(["IT", "IKT", "HR", "BIM", "CNC", "PR", "SEO", "CAD"]);
  const words = title
    .split(" ")
    .map((word) => (keep.has(word) ? word : word.toLowerCase()));
  const first = words[0];
  words[0] = keep.has(first)
    ? first
    : first.charAt(0).toUpperCase() + first.slice(1);
  return words.join(" ");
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

const remoteLabel = { remote: "Attālināti", hybrid: "Hibrīddarbs" } as const;

/** Workload, schedule and remote work as one line, e.g. "Pilna slodze · Summētais darba laiks · 40 st./ned.". */
export function vacancyTerms(
  item: Pick<Vacancy, "workload" | "schedule" | "hours_per_week"> &
    Partial<Pick<Vacancy, "remote">>,
): string {
  const workload =
    item.workload === "Viena vesela slodze" ? "Pilna slodze" : item.workload;
  return [
    workload,
    item.schedule,
    item.hours_per_week ? `${number(item.hours_per_week)} st./ned.` : null,
    item.remote ? remoteLabel[item.remote] : null,
  ]
    .filter(Boolean)
    .join(" · ");
}

/** The history chart needs at least two months to say anything about a trend. */
export const hasTrend = (history: readonly VacancyMonth[]) =>
  history.length >= 2;
