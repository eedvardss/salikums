import { date, number } from "./format.ts";
import {
  eur,
  sharePercent,
  type Construction,
  type ConstructionYear,
} from "./procurement-extras.ts";

const missing = "—";

/** What the construction-merchant register states about the company. */
export function constructionFacts(
  { specialists }: Construction,
  register: NonNullable<Construction["register"]>,
): [label: string, value: string | null][] {
  return [
    [
      "Statuss",
      register.status +
        (register.status_since ? ` kopš ${date(register.status_since)}` : ""),
    ],
    [
      "Kvalifikācijas klase",
      register.class
        ? register.class +
          (register.class_since ? ` no ${date(register.class_since)}` : "")
        : null,
    ],
    [
      "Reģistrēts",
      register.registered_on ? date(register.registered_on) : null,
    ],
    ["Reģistra numurs", register.register_number],
    ["Darbības sfēras", register.areas ? number(register.areas) : null],
    [
      "Sertificēti būvspeciālisti",
      specialists != null ? number(specialists) : null,
    ],
  ];
}

type YearColumn = {
  label: string;
  /** For a narrow screen, where the label stands beside each value. */
  short: string;
  text: (year: ConstructionYear) => string;
};

const revenue: YearColumn = {
  label: "Ieņēmumi",
  short: "Ieņēmumi",
  text: (year) => eur(year.revenue),
};
const staff: YearColumn = {
  label: "Nodarbinātie",
  short: "Nodarbinātie",
  text: (year) => (year.staff != null ? number(year.staff) : missing),
};
const works: YearColumn[] = [
  {
    label: "Būvdarbi Latvijā",
    short: "Latvijā",
    text: (year) => eur(year.works_lv),
  },
  {
    label: "Būvdarbi ārpus Latvijas",
    short: "Ārpus Latvijas",
    text: (year) => eur(year.works_abroad),
  },
  {
    label: "Nodots apakšuzņēmējiem",
    short: "Apakšuzņēmējiem",
    text: (year) => sharePercent(year.subcontracted_share) ?? missing,
  },
];

/** What the company declares each year; works and subcontracting only when stated. */
export function constructionColumns(years: ConstructionYear[]) {
  const detailed = years.some(
    (year) => year.works_lv != null || year.works_abroad != null,
  );
  return detailed ? [revenue, ...works, staff] : [revenue, staff];
}
