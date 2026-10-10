import test from "node:test";
import assert from "node:assert/strict";
import {
  hasTrend,
  linkLabel,
  monthLabel,
  portalLabel,
  salarySpan,
  vacancySalary,
  vacancyTerms,
  vacancyTitle,
} from "../lib/vacancies.ts";

const vacancy = (extra = {}) => ({
  id: "nva:vacancies:261003-2",
  record_number: "261003-2",
  title: "PASTNIEKS",
  category: null,
  salary_from: 820,
  salary_to: 990,
  salary_unit: "month",
  salary_basis: null,
  workload: "Viena vesela slodze",
  schedule: "Summētais darba laiks",
  hours_per_week: null,
  remote: null,
  location: "Rīga",
  posted_on: "2026-10-03",
  updated_on: "2026-10-06",
  valid_until: "2026-10-16",
  url: "https://cvvp.nva.gov.lv/#/pub/vakances/1",
  first_seen_on: "2026-10-10",
  source: "nva:vacancies",
  portal: "nva.gov.lv",
  link_method: null,
  via_agency: null,
  via_label: null,
  ...extra,
});

const clean = (text) => text.replace(/\s/g, " ");

test("salary reads as a range, a single figure, an hourly rate or nothing", () => {
  assert.equal(clean(vacancySalary(vacancy())), "820–990 €/mēn.");
  assert.equal(
    clean(vacancySalary(vacancy({ salary_from: 1107, salary_to: 1107 }))),
    "1107 €/mēn.",
  );
  assert.equal(
    clean(
      vacancySalary(
        vacancy({ salary_from: 4.76, salary_to: 5.25, salary_unit: "hour" }),
      ),
    ),
    "4,76–5,25 €/st.",
  );
  assert.equal(
    clean(vacancySalary(vacancy({ salary_from: null, salary_to: 2100 }))),
    "līdz 2100 €/mēn.",
  );
  assert.equal(
    clean(vacancySalary(vacancy({ salary_from: 1700, salary_to: null }))),
    "no 1700 €/mēn.",
  );
  assert.equal(
    clean(
      vacancySalary(
        vacancy({
          salary_from: 2600,
          salary_to: 3500,
          salary_basis: "gross",
        }),
      ),
    ),
    "2600–3500 €/mēn. bruto",
  );
  assert.equal(
    vacancySalary(
      vacancy({ salary_from: null, salary_to: null, salary_unit: null }),
    ),
    "",
  );
});

test("the salary span covers monthly pay only", () => {
  const items = [
    vacancy(),
    vacancy({ salary_from: 1500, salary_to: 3000 }),
    vacancy({ salary_from: 4.7, salary_to: 4.7, salary_unit: "hour" }),
  ];
  assert.equal(clean(salarySpan(items)), "820–3000 €/mēn.");
  assert.equal(salarySpan([items[2]]), "");
  assert.equal(salarySpan([]), "");
});

test("terms, month labels and the two-month trend rule", () => {
  assert.equal(
    vacancyTerms(vacancy({ hours_per_week: 40 })),
    "Pilna slodze · Summētais darba laiks · 40 st./ned.",
  );
  assert.equal(vacancyTerms(vacancy({ workload: null, schedule: null })), "");
  assert.equal(monthLabel("2026-10"), "okt. 2026");
  assert.equal(monthLabel("bad"), "bad");
  const month = { month: "2026-10", snapshot_on: "2026-10-10" };
  assert.equal(hasTrend([{ ...month, open_vacancies: 3 }]), false);
  assert.equal(
    hasTrend([
      { ...month, open_vacancies: 3 },
      { month: "2026-11", snapshot_on: "2026-11-02", open_vacancies: 5 },
    ]),
    true,
  );
});

test("portal labels, remote work and capitalised professions", () => {
  assert.equal(portalLabel("cv.lv"), "CV.lv");
  assert.equal(portalLabel("nva.gov.lv"), "NVA");
  assert.equal(portalLabel("example.lv"), "example.lv");
  assert.equal(
    vacancyTerms(vacancy({ workload: "Pilna slodze", remote: "hybrid" })),
    "Pilna slodze · Summētais darba laiks · Hibrīddarbs",
  );
  assert.equal(vacancyTitle("PASTNIEKS"), "Pastnieks");
  assert.equal(
    vacancyTitle("TIRDZNIECĪBAS ZĀLES DARBINIEKS"),
    "Tirdzniecības zāles darbinieks",
  );
  assert.equal(vacancyTitle("IT SPECIĀLISTS"), "IT speciālists");
  assert.equal(
    vacancyTitle("Business Support Specialist"),
    "Business Support Specialist",
  );
  assert.equal(vacancyTitle("2024"), "2024");
});

test("the link label says how the employer was found and which agency posted the ad", () => {
  assert.equal(linkLabel(vacancy()), "");
  assert.equal(
    linkLabel(vacancy({ link_method: 1 })),
    "pēc reģistrācijas numura",
  );
  assert.equal(linkLabel(vacancy({ link_method: 2 })), "pēc nosaukuma");
  assert.equal(linkLabel(vacancy({ link_method: 3 })), "pēc nosaukuma");
  assert.equal(
    linkLabel(vacancy({ link_method: 4 })),
    "pēc sludinājuma teksta",
  );
  assert.equal(
    linkLabel(
      vacancy({
        link_method: 4,
        via_agency: "40003900044",
        via_label: "CV-Online Recruitment",
      }),
    ),
    "caur CV-Online Recruitment",
  );
});
