import test from "node:test";
import assert from "node:assert/strict";
import {
  onDate,
  profitSentence,
  roundMoney,
  staffSentence,
  statusSentence,
  turnoverSentence,
} from "./company-sentences.ts";

const report = {
  year: 2024,
  currency: "EUR",
  turnover: 1_070_000,
  profit_after_tax: -20_500,
  employees: 21,
};
const plain = (text) => text.replaceAll("\u00a0", " ");

test("dates read as in a sentence; partial dates give nothing", () => {
  assert.equal(onDate("1992-01-13"), "1992. gada 13. janvārī");
  assert.equal(onDate("1992"), null);
  assert.equal(onDate(null), null);
});

test("money is rounded to a readable scale", () => {
  assert.equal(plain(roundMoney(1_204_272_700, "EUR")), "1,2 mljrd. EUR");
  assert.equal(plain(roundMoney(39_992_707, "EUR")), "40 milj. EUR");
  assert.equal(plain(roundMoney(350_400, "EUR")), "350 tūkst. EUR");
});

test("status names the registration or the end of activity", () => {
  assert.equal(
    statusSentence({ status: "active", registered_on: "2001-05-02" }),
    "Reģistrā aktīvs, reģistrēts 2001. gada 2. maijā.",
  );
  assert.equal(
    statusSentence({ status: "inactive", terminated_on: "2020-12-31" }),
    "Reģistrā vairs nav aktīvs, darbība izbeigta 2020. gada 31. decembrī.",
  );
});

test("turnover is compared only with a positive earlier year", () => {
  assert.equal(
    turnoverSentence(report, { turnover: 1_000_000 }),
    "2024. gadā apgrozījums bija 1,1 milj. EUR, par 7% vairāk nekā gadu iepriekš.",
  );
  assert.equal(
    turnoverSentence(report, { turnover: 0 }),
    "2024. gadā apgrozījums bija 1,1 milj. EUR.",
  );
});

test("a loss is named as one and unknown figures stay unsaid", () => {
  assert.equal(
    profitSentence(report),
    "Zaudējumi pēc nodokļiem: 21 tūkst. EUR.",
  );
  assert.equal(staffSentence(report), "Vidēji gadā strādāja 21 darbinieks.");
  assert.equal(turnoverSentence({ ...report, turnover: null }), null);
  assert.equal(profitSentence(undefined), null);
});

test("a report without employees says so instead of counting zero", () => {
  assert.equal(staffSentence({ employees: 0 }), "Darbinieku nebija.");
});
