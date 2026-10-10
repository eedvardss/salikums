import test from "node:test";
import assert from "node:assert/strict";
import {
  hasTrend,
  monthLabel,
  salarySpan,
  vacancySalary,
  vacancyTerms,
} from "../lib/vacancies.ts";

const vacancy = (extra = {}) => ({
  id: "nva:vacancies:261003-2",
  record_number: "261003-2",
  title: "PASTNIEKS",
  category: null,
  salary_from: 820,
  salary_to: 990,
  salary_unit: "month",
  workload: "Viena vesela slodze",
  schedule: "Summētais darba laiks",
  hours_per_week: null,
  location: "Rīga",
  posted_on: "2026-10-03",
  updated_on: "2026-10-06",
  valid_until: "2026-10-16",
  url: "https://cvvp.nva.gov.lv/#/pub/vakances/1",
  first_seen_on: "2026-10-10",
  source: "nva:vacancies",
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
    "2100 €/mēn.",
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
