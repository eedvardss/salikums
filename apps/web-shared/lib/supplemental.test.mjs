import assert from "node:assert/strict";
import test from "node:test";
import {
  quarterlyTaxes,
  visibleFields,
  groupedSources,
  safeUrl,
} from "./supplemental.ts";

test("quarterly taxes sort chronologically and preserve scale, missing values, refunds and employees", () => {
  const rows = quarterlyTaxes([
    { Taksacijas_gads_ceturksnis: "2025. gada 4. ceturksnis" },
    {
      Taksacijas_gads_ceturksnis: "2026. gada 2. ceturksnis",
      Samaksato_VID_administreto_nodoklu_kopsumma_tukst_EUR: "133.19",
      Taja_skaita_IIN_summa: "22,71",
      Taja_skaita_VSAOI_summa: "",
      Taja_skaita_PVN_iemaksa: "-1.23",
      Taja_skaita_PVN_atmaksa: "0.00",
      Videjais_nodarbinato_personu_skaits_cilv: "26",
    },
  ]);
  assert.equal(rows[0].period, "2026 · 2. cet.");
  assert.equal(rows[0].total_paid, 133190);
  assert.equal(rows[0].personal_income_tax, 22710);
  assert.equal(rows[0].social_insurance, null);
  assert.equal(rows[0].vat_paid, -1230);
  assert.equal(rows[0].vat_refunded, 0);
  assert.equal(rows[0].employees, 26);
  assert.equal(rows[1].total_paid, null);
  assert.equal(rows[0].pay_taxes_withheld, false);
});
test("quarterly taxes carry the API's small-staff withholding flag", () => {
  const [row] = quarterlyTaxes([
    {
      Taksacijas_gads_ceturksnis: "2026. gada 2. ceturksnis",
      Samaksato_VID_administreto_nodoklu_kopsumma_tukst_EUR: "1.20",
      Videjais_nodarbinato_personu_skaits_cilv: "1",
      pay_taxes_withheld: true,
    },
  ]);
  assert.equal(row.pay_taxes_withheld, true);
  assert.equal(row.personal_income_tax, null);
  assert.equal(row.social_insurance, null);
  assert.equal(row.total_paid, 1200);
});
test("curated records retain zeroes and Latvian statuses without IDs or untranslated enums", () => {
  assert.deepEqual(
    visibleFields("equity_capitals", {
      id: "123",
      amount: 0,
      equity_capital_type: "PAID_UP_EQUITY",
      equity_capital_type_text: "Apmaksātais pamatkapitāls",
      date_from: null,
    }).map((f) => [f.label, f.value]),
    [
      ["Veids", "Apmaksātais pamatkapitāls"],
      ["Summa", "0"],
    ],
  );
  const fields = visibleFields("insolvency_legal_person_proceeding", {
    proceeding_form: "LEGAL_PROTECTION",
    proceeding_type: "NEW_UNKNOWN",
    court_name: "Tiesa",
    proceeding_ended_on: "2025-01-02",
  });
  assert.equal(fields[0].value, "Tiesiskā aizsardzība");
  assert.equal(
    fields.some((f) => f.value === "NEW_UNKNOWN"),
    false,
  );
  assert.equal(
    fields.some((f) => f.key === "proceeding_ended_on"),
    true,
  );
});
test("source copies collapse by dataset and URL without discarding date coverage", () => {
  const result = groupedSources([
    {
      name: "eis_contracts",
      url: "https://data.gov.lv",
      observed_at: "2026-09-20",
    },
    {
      name: "eis_contracts",
      url: "https://data.gov.lv",
      observed_at: "2026-09-18",
    },
    { name: "register", url: "https://data.gov.lv", observed_at: "2026-09-20" },
  ]);
  assert.equal(result.length, 2);
  assert.equal(result[0].first, "2026-09-18");
  assert.equal(result[0].last, "2026-09-20");
  assert.equal(result[0].name, "Publisko iepirkumu līgumi");
});
test("only web links become source actions", () => {
  assert.equal(safeUrl("javascript:alert(1)"), null);
  assert.equal(safeUrl(""), null);
  assert.equal(safeUrl("https://data.gov.lv"), "https://data.gov.lv/");
});
