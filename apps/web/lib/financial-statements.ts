import type { Financial } from "./types";

type Field = readonly [
  key: string,
  label: string,
  emphasis?: "total" | "profit",
];
type Group = { title: string; fields: readonly Field[] };
export type StatementKind = "balance" | "income" | "cash_flow";

// Only documented monetary fields reach the UI. IDs and unknown source keys stay in the API.
const groups: Record<StatementKind, Group[]> = {
  balance: [
    {
      title: "Aktīvi",
      fields: [
        ["intangible_assets", "Nemateriālie ieguldījumi"],
        ["fixed_assets", "Pamatlīdzekļi"],
        ["investments", "Ilgtermiņa finanšu ieguldījumi"],
        ["total_non_current_assets", "Ilgtermiņa ieguldījumi kopā", "total"],
        ["inventories", "Krājumi"],
        ["accounts_receivable", "Debitori"],
        ["marketable_securities", "Īstermiņa finanšu ieguldījumi"],
        ["cash", "Nauda"],
        ["total_current_assets", "Apgrozāmie līdzekļi kopā", "total"],
        ["total_assets", "Aktīvi kopā", "total"],
      ],
    },
    {
      title: "Pasīvi",
      fields: [
        ["equity", "Pašu kapitāls", "total"],
        ["provisions", "Uzkrājumi"],
        ["non_current_liabilities", "Ilgtermiņa kreditori"],
        ["current_liabilities", "Īstermiņa kreditori"],
        [
          "future_housing_repairs_payments",
          "Maksājumi dzīvojamās mājas nākotnes remontiem",
        ],
        ["total_equities", "Pasīvi kopā", "total"],
      ],
    },
  ],
  income: [
    {
      title: "Pamatdarbība",
      fields: [
        ["net_turnover", "Neto apgrozījums", "total"],
        ["by_nature_inventory_change", "Produkcijas krājumu izmaiņas"],
        [
          "by_nature_long_term_investment_expenses",
          "Kapitalizētās ilgtermiņa ieguldījumu izmaksas",
        ],
        [
          "by_nature_other_operating_revenues",
          "Pārējie saimnieciskās darbības ieņēmumi",
        ],
        ["by_nature_material_expenses", "Materiālu izmaksas"],
        ["by_nature_labour_expenses", "Personāla izmaksas"],
        [
          "by_nature_depreciation_expenses",
          "Nolietojums un vērtības samazinājums",
        ],
        [
          "by_function_cost_of_goods_sold",
          "Pārdoto preču un pakalpojumu pašizmaksa",
        ],
        ["by_function_gross_profit", "Bruto peļņa / zaudējumi", "profit"],
        ["by_function_selling_expenses", "Pārdošanas izmaksas"],
        ["by_function_administrative_expenses", "Administrācijas izmaksas"],
        [
          "by_function_other_operating_revenues",
          "Pārējie saimnieciskās darbības ieņēmumi",
        ],
        ["other_operating_expenses", "Pārējās saimnieciskās darbības izmaksas"],
      ],
    },
    {
      title: "Finanšu rezultāts",
      fields: [
        ["equity_investment_earnings", "Ieņēmumi no līdzdalības"],
        [
          "other_long_term_investment_earnings",
          "Ieņēmumi no pārējiem ilgtermiņa finanšu ieguldījumiem",
        ],
        ["other_interest_revenues", "Procentu un tamlīdzīgi ieņēmumi"],
        [
          "investment_fair_value_adjustments",
          "Finanšu ieguldījumu vērtības korekcijas",
        ],
        ["interest_expenses", "Procentu un tamlīdzīgas izmaksas"],
        ["extra_revenues", "Ārkārtas ieņēmumi"],
        ["extra_expenses", "Ārkārtas izmaksas"],
        [
          "income_before_income_taxes",
          "Peļņa / zaudējumi pirms nodokļa",
          "profit",
        ],
        ["provision_for_income_taxes", "Uzņēmumu ienākuma nodoklis"],
        [
          "income_after_income_taxes",
          "Peļņa / zaudējumi pēc nodokļa",
          "profit",
        ],
        ["other_taxes", "Pārējie nodokļi"],
        ["extra_dividends", "Ārkārtas dividendes"],
        ["net_income", "Pārskata gada peļņa / zaudējumi", "profit"],
      ],
    },
  ],
  cash_flow: [
    {
      title: "Pamatdarbība · tiešā metode",
      fields: [
        ["cfo_dm_cash_received_from_customers", "Ieņēmumi no pircējiem"],
        [
          "cfo_dm_cash_paid_to_suppliers_employees",
          "Maksājumi piegādātājiem un darbiniekiem",
        ],
        ["cfo_dm_other_cash_received_paid", "Pārējie ieņēmumi un maksājumi"],
        [
          "cfo_dm_operating_cash_flow",
          "Pamatdarbības bruto naudas plūsma",
          "total",
        ],
        ["cfo_dm_interest_paid", "Samaksātie procenti"],
        ["cfo_dm_income_taxes_paid", "Samaksātais uzņēmumu ienākuma nodoklis"],
        ["cfo_dm_extra_items_cash_flow", "Ārkārtas posteņu naudas plūsma"],
        [
          "cfo_dm_net_operating_cash_flow",
          "Pamatdarbības neto naudas plūsma",
          "total",
        ],
      ],
    },
    {
      title: "Pamatdarbība · netiešā metode",
      fields: [
        [
          "cfo_im_income_before_income_taxes",
          "Peļņa / zaudējumi pirms nodokļa",
          "profit",
        ],
        [
          "cfo_im_income_before_changes_in_working_capital",
          "Peļņa pirms apgrozāmo līdzekļu izmaiņām",
        ],
        [
          "cfo_im_operating_cash_flow",
          "Pamatdarbības bruto naudas plūsma",
          "total",
        ],
        ["cfo_im_interest_paid", "Samaksātie procenti"],
        ["cfo_im_income_taxes_paid", "Samaksātais uzņēmumu ienākuma nodoklis"],
        ["cfo_im_extra_items_cash_flow", "Ārkārtas posteņu naudas plūsma"],
        [
          "cfo_im_net_operating_cash_flow",
          "Pamatdarbības neto naudas plūsma",
          "total",
        ],
      ],
    },
    {
      title: "Ieguldīšana",
      fields: [
        ["cfi_acquisition_of_stocks_shares", "Akciju un daļu iegāde"],
        [
          "cfi_sale_proceeds_from_stocks_shares",
          "Ieņēmumi no akciju un daļu pārdošanas",
        ],
        [
          "cfi_acquisition_of_fixed_assets_intangible_assets",
          "Pamatlīdzekļu un nemateriālo ieguldījumu iegāde",
        ],
        [
          "cfi_sale_proceeds_from_fixed_assets_intangible_assets",
          "Ieņēmumi no pamatlīdzekļu un nemateriālo ieguldījumu pārdošanas",
        ],
        ["cfi_loans_made", "Izsniegtie aizdevumi"],
        ["cfi_repayments_of_loans_received", "Saņemtā aizdevumu atmaksa"],
        ["cfi_interest_received", "Saņemtie procenti"],
        ["cfi_dividends_received", "Saņemtās dividendes"],
        [
          "cfi_net_investing_cash_flow",
          "Ieguldīšanas neto naudas plūsma",
          "total",
        ],
      ],
    },
    {
      title: "Finansēšana",
      fields: [
        [
          "cff_proceeds_from_stocks_bonds_issuance_or_contributed_capital",
          "Ieņēmumi no kapitāla ieguldījumiem un vērtspapīru emisijas",
        ],
        ["cff_loans_received", "Saņemtie aizņēmumi"],
        [
          "cff_subsidies_grants_donations_received",
          "Saņemtās subsīdijas, dotācijas un ziedojumi",
        ],
        ["cff_repayments_of_loans_made", "Aizņēmumu atmaksa"],
        ["cff_repayments_of_lease_obligations", "Līzinga saistību atmaksa"],
        ["cff_dividends_paid", "Izmaksātās dividendes"],
        [
          "cff_net_financing_cash_flow",
          "Finansēšanas neto naudas plūsma",
          "total",
        ],
      ],
    },
    {
      title: "Naudas atlikums",
      fields: [
        ["effect_of_exchange_rate_change", "Valūtas kursu izmaiņu ietekme"],
        ["net_increase", "Naudas neto pieaugums / samazinājums", "total"],
        ["at_beginning_of_year", "Nauda gada sākumā"],
        ["at_end_of_year", "Nauda gada beigās", "total"],
      ],
    },
  ],
};

// Match the API's supported scales. Never assume a missing or unknown scale is one.
export function statementScale(report: Financial): number | null {
  const scale = report.raw?.metadata?.rounded_to_nearest;
  return scale === "ONES" ? 1 : scale === "THOUSANDS" ? 1000 : null;
}

export function statementGroups(report: Financial, kind: StatementKind) {
  const scale = statementScale(report);
  if (scale === null) return [];
  const raw = report.raw?.[kind] || {};
  return groups[kind]
    .map(({ title, fields }) => ({
      title,
      rows: fields.flatMap(([key, label, emphasis]) => {
        const value = raw[key];
        return typeof value === "number" &&
          Number.isFinite(value) &&
          Number.isFinite(value * scale)
          ? [{ key, label, emphasis, value: value * scale }]
          : [];
      }),
    }))
    .filter((group) => group.rows.length > 0);
}
