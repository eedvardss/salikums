import { date, money, number } from "./format.ts";

/** Presentation adapters for published register fields. Unknown/internal fields stay out of the UI. */
export type Row = Record<string, unknown>;
export const quarterSection = "pdb_samaksato_nodoklu_kopsummas_cet";
export function textValue(value: unknown): string | null {
  return typeof value === "string" && value.trim()
    ? value.trim()
    : typeof value === "number" && Number.isFinite(value)
      ? String(value)
      : null;
}
export function numeric(value: unknown): number | null {
  const text = textValue(value)?.replace(/\s/g, "").replace(",", ".");
  if (!text || !/^-?\d+(?:\.\d+)?$/.test(text)) return null;
  const parsed = Number(text);
  return Number.isFinite(parsed) ? parsed : null;
}
export function quarterlyTaxes(rows: Row[]) {
  // VID publishes every monetary column in this dataset in thousands of EUR.
  const amount = (r: Row, key: string) => {
    const n = numeric(r[key]);
    return n === null ? null : Math.round(n * 100000) / 100;
  };
  return rows
    .map((r) => {
      const raw =
        textValue(r.Taksacijas_gads_ceturksnis) || "Periods nav norādīts";
      const parts = raw.match(/(\d{4}).*?([1-4])\.\s*ceturksnis/);
      return {
        period: parts ? `${parts[1]} · ${parts[2]}. cet.` : raw,
        order: parts ? Number(parts[1]) * 4 + Number(parts[2]) : 0,
        total_paid: amount(
          r,
          "Samaksato_VID_administreto_nodoklu_kopsumma_tukst_EUR",
        ),
        personal_income_tax: amount(r, "Taja_skaita_IIN_summa"),
        social_insurance: amount(r, "Taja_skaita_VSAOI_summa"),
        pay_taxes_withheld: r.pay_taxes_withheld === true,
        vat_paid: amount(r, "Taja_skaita_PVN_iemaksa"),
        vat_refunded: amount(r, "Taja_skaita_PVN_atmaksa"),
        employees: numeric(r.Videjais_nodarbinato_personu_skaits_cilv),
      };
    })
    .sort((a, b) => b.order - a.order);
}
export const sourceLabels: Record<string, string> = {
  register: "Uzņēmumu reģistrs",
  financial_statements: "Gada pārskati",
  income_statements: "Peļņas vai zaudējumu aprēķini",
  balance_sheets: "Bilances",
  cash_flow_statements: "Naudas plūsmas pārskati",
  officers: "Amatpersonas",
  members: "Dalībnieki",
  stockholders: "Akcionāri",
  beneficial_owners: "Patiesie labuma guvēji",
  register_name_history: "Iepriekšējie nosaukumi",
  equity_capitals: "Pamatkapitāls",
  area_of_activity: "Darbības jomas",
  liquidations: "Likvidācijas",
  suspensions_prohibitions: "Darbības apturēšana un aizliegumi",
  securing_measures: "Nodrošinājumi",
  insolvency_legal_person_proceeding: "Maksātnespējas procesi",
  special_statuses: "Īpašie statusi",
  sanctions: "Sankciju ieraksti",
  farm_land: "Lauksaimniecības zeme",
  memorandum_date: "Dibināšanas dokumenti",
  religious_affiliations: "Reliģiskā piederība",
  areas_of_activity_of_associations_foundations: "Biedrību darbības jomas",
  political_parties: "Politiskās partijas",
  arbitration_list: "Šķīrējtiesas",
  arbitration_members: "Šķīrējtiesu sastāvs",
  akf_data: "Ārvalstu komersanta filiāle",
  property_investment_appraisers_list: "Mantiskā ieguldījuma vērtētāji",
  members_joint_owners: "Dalībnieku kopīpašums",
  stockholders_joint_owners: "Akcionāru kopīpašums",
  reorganizations: "Reorganizācijas",
  deminimis: "De minimis atbalsts",
  ppi_public_persons_institutions: "Publisko personu iestādes",
  ppi_delegated_entities: "Deleģētie uzdevumi",
  eis_contracts: "Publisko iepirkumu līgumi",
  eu_projects: "ES fondu projekti",
  pdb_nm_komersantu_samaksato_nodoklu_kopsumas_odata: "VID gada nodokļi",
  [quarterSection]: "VID ceturkšņu nodokļi",
  pdb_pvnmaksataji_odata: "PVN maksātāji",
  reitings_uznemumi: "VID nodokļu maksātāju reitingi",
  pdb_saimndarbibaaptureta_odata: "VID apturēta saimnieciskā darbība",
  vat_history: "PVN reģistrācijas vēsture",
  "vid:min_wage": "VID: darba devēji ar vidējo algu ≤ minimālā",
  "vid:public_benefit": "VID: sabiedriskā labuma organizācijas",
  "vid:excise": "VID: akcīzes preču speciālās atļaujas",
  "ptac:blacklist": "PTAC melnais saraksts",
  "ptac:decisions": "PTAC lēmumi",
  "ptac:commitments": "PTAC rakstveida apņemšanās",
  "ptac:consumer_credit": "PTAC: patērētāju kreditēšana",
  "ptac:debt_recovery": "PTAC: parāda atgūšana",
  "ptac:mortgage_credit_intermediaries": "PTAC: hipotekāro kredītu starpnieki",
  "ptac:tourism": "PTAC: tūrisma pakalpojumi",
  "iub:complaints": "IUB sūdzības",
  "ur:interest_representatives": "UR interešu pārstāvju saraksts",
};
type Field = [
  key: string,
  label: string,
  format?: "date" | "number" | "money" | "eur",
];
const since: Field = ["date_from", "Kopš", "date"];
const registered: Field = ["registered_on", "Reģistrēts", "date"];
export const sectionFields: Record<string, Field[]> = {
  register_name_history: [
    ["name", "Nosaukums"],
    ["date_to", "Līdz", "date"],
  ],
  equity_capitals: [
    ["equity_capital_type_text", "Veids"],
    ["amount", "Summa", "money"],
    since,
  ],
  memorandum_date: [["document_date", "Dokumenta datums", "date"], registered],
  area_of_activity: [["area_of_activity", "Darbības joma"]],
  areas_of_activity_of_associations_foundations: [
    ["area_of_activity", "Darbības joma"],
  ],
  liquidations: [
    ["liquidation_type_text", "Veids"],
    since,
    ["grounds_for_liquidation", "Pamatojums"],
    registered,
  ],
  suspensions_prohibitions: [
    ["suspension_code_text", "Ierobežojums"],
    since,
    ["ground_for", "Pamatojums"],
  ],
  securing_measures: [
    ["securing_measure_type_text", "Nodrošinājums"],
    ["type_details", "Apraksts"],
    since,
    ["case_number", "Lietas numurs"],
    ["institution_name", "Iestāde"],
  ],
  insolvency_legal_person_proceeding: [
    ["proceeding_form", "Process"],
    ["proceeding_type", "Tvērums"],
    ["proceeding_subtype", "Procesa veids"],
    ["proceeding_resolution_name", "Nolēmums"],
    ["proceeding_started_on", "Procesa sākums", "date"],
    ["proceeding_ended_on", "Procesa beigas", "date"],
    ["court_case_initial_number", "Lietas numurs"],
    ["court_name", "Tiesa"],
    [
      "creditor_applications_deadline_date",
      "Kreditoru pieteikumu termiņš",
      "date",
    ],
  ],
  special_statuses: [since],
  sanctions: [
    ["sanctions_subject_name", "Sankciju subjekts"],
    ["position_text_lv", "Amats"],
    ["list_text", "Saraksts"],
    ["program", "Programma"],
    ["entry_date", "Iekļauts sarakstā", "date"],
    ["legal_base", "Tiesiskais pamats"],
  ],
  farm_land: [
    ["address", "Adrese"],
    ["area_in_hectares", "Platība (ha)", "number"],
    ["land_area", "Zemes platība"],
    since,
  ],
  religious_affiliations: [
    ["religious_affiliation_text", "Reliģiskā piederība"],
    ["territory_of_activity", "Darbības teritorija"],
  ],
  political_parties: [
    ["legal_form_code_text", "Veids"],
    registered,
    ["liquidation_type_text", "Likvidācija"],
    ["notes", "Piezīmes"],
  ],
  arbitration_list: [
    ["info", "Informācija"],
    ["address", "Adrese"],
    registered,
  ],
  arbitration_members: [["name", "Vārds vai nosaukums"], since, registered],
  akf_data: [
    ["company_name", "Ārvalstu komersants"],
    ["foreign_registration_number", "Ārvalsts reģistrācijas numurs"],
    ["company_address", "Adrese ārvalstī"],
    ["country", "Valsts"],
    ["register", "Reģistrs"],
    ["paid_up_equity", "Apmaksātais kapitāls", "money"],
    ["signed_up_equity", "Parakstītais kapitāls", "money"],
  ],
  property_investment_appraisers_list: [
    ["area", "Vērtēšanas joma"],
    ["document_institution", "Dokumenta izdevējs"],
    ["document_date", "Dokumenta datums", "date"],
    ["document_expire_date", "Derīgs līdz", "date"],
    ["territory", "Teritorija"],
  ],
  pdb_saimndarbibaaptureta_odata: [
    ["Lemuma_datums", "Lēmuma datums", "date"],
    ["Aizliegts_veikt_darijumus_no", "Darījumi aizliegti no", "date"],
    ["Aizliegts_veikt_darijumus_lidz", "Darījumi aizliegti līdz", "date"],
    ["Lemuma_par_atjaunosanu_datums", "Darbība atjaunota", "date"],
  ],
  deminimis: [
    ["project_title", "Projekts"],
    ["assigner_title", "Piešķīrējs"],
    ["program_title", "Programma"],
    ["assigned_amount", "Piešķirtā summa", "eur"],
    ["assign_date", "Piešķirts", "date"],
    ["instrument_title", "Atbalsta veids"],
    ["regul_title", "Regulējums"],
  ],
  ppi_public_persons_institutions: [
    ["establishedOn", "Izveidota", "date"],
    ["registeredOn", "Reģistrēta", "date"],
    ["removedOn", "Izslēgta", "date"],
    ["statusDetails", "Statuss"],
    ["higherAuthorityName", "Augstākā iestāde"],
    ["establishingActTitle", "Dibināšanas akts"],
    ["establishingActDate", "Akta datums", "date"],
    ["address", "Adrese"],
  ],
  ppi_delegated_entities: [
    ["name", "Iestāde"],
    ["registrationNumber", "Iestādes reģistrācijas numurs"],
    ["delegatedEntityName", "Deleģētā persona"],
    ["delegatedEntityRegisteredOn", "Reģistrēts", "date"],
    ["delegatedEntityRemovedOn", "Izslēgts", "date"],
  ],
  members_joint_owners: [["name", "Kopīpašnieks"]],
  stockholders_joint_owners: [["name", "Kopīpašnieks"]],
  reorganizations: [
    ["reorganization_type_text", "Veids"],
    ["source_entity_regcode", "Sākotnējais uzņēmums"],
    ["final_entity_regcode", "Iegūstošais uzņēmums"],
    ["registered", "Reģistrēts", "date"],
  ],
  eu_projects: [
    ["ProjektaNosaukums", "Projekts"],
    ["ProjektaNumurs", "Projekta numurs"],
    ["relationship_field", "Uzņēmuma loma"],
    ["ProjektaStatuss", "Statuss"],
    ["LigumaNoslegsanasDatums", "Līgums noslēgts", "date"],
    ["SakumaDatums", "Sākums", "date"],
    ["BeiguDatums", "Beigas", "date"],
    ["ProjektaIeviesanasSakumaDatums", "Sākums", "date"],
    ["ProjektaIeviesanasBeiguDatums", "Beigas", "date"],
    ["KopejaisFinansejums", "Kopējais finansējums", "eur"],
    ["ProjektaKopejasIzmaksas", "Projekta izmaksas", "eur"],
    ["EsFonduLidzfinansejums", "ES fondu līdzfinansējums", "eur"],
    [
      "ProjektamPieskirtaisESFonduLidzfinansejums",
      "Piešķirtais ES līdzfinansējums",
      "eur",
    ],
    [
      "UzProjektuAttiecinamaSummaBezPvn",
      "Attiecināmā līguma summa bez PVN",
      "eur",
    ],
    ["SummaBezPvn", "Līguma summa bez PVN", "eur"],
    ["IepirkumaProcedurasIdentifikacijasNr", "Iepirkuma numurs"],
    ["LemumaPublicesanasDatums", "Lēmums publicēts", "date"],
    ["AtbildigaIestade", "Atbildīgā iestāde"],
    ["NozaresMinistrija", "Nozares ministrija"],
  ],
  vat_history: [
    ["Numurs", "PVN numurs"],
    ["Registrets", "Reģistrēts", "date"],
    ["Izslegts", "Izslēgts", "date"],
  ],
};
export function visibleFields(section: string, row: Row) {
  return (sectionFields[section] || []).flatMap(([key, label, format]) => {
    const enums: Record<string, Record<string, string>> = {
      proceeding_form: {
        INSOLVENCY: "Maksātnespēja",
        LEGAL_PROTECTION: "Tiesiskā aizsardzība",
        OUT_OF_COURT_LEGAL_PROTECTION: "Ārpustiesas tiesiskā aizsardzība",
      },
      proceeding_type: {
        NATIONAL: "Latvijas process",
        CROSS_BORDER: "Pārrobežu process",
      },
      proceeding_subtype: {
        MAIN: "Galvenais process",
        SECONDARY: "Sekundārais process",
      },
      relationship_field: {
        IesniedzejaRegNo: "Iesniedzējs",
        RegNr: "Sadarbības partneris",
        IzpilditajaRegNo: "Izpildītājs",
      },
    };
    const raw = textValue(row[key]);
    const value = raw && enums[key] ? (enums[key][raw] ?? null) : raw;
    return value === null ? [] : [{ key, label, value, format }];
  });
}
export function safeUrl(value: unknown): string | null {
  if (typeof value !== "string") return null;
  try {
    const url = new URL(value);
    return ["https:", "http:"].includes(url.protocol) ? url.href : null;
  } catch {
    return null;
  }
}
export function groupedSources<
  T extends { name: string; url: string; observed_at: string },
>(sources: T[]) {
  const grouped = new Map<
    string,
    { name: string; url: string; first: string; last: string }
  >();
  for (const source of sources) {
    const key = `${source.name}:${source.url}`;
    const existing = grouped.get(key);
    if (existing) {
      existing.first = [existing.first, source.observed_at].sort()[0];
      existing.last = [existing.last, source.observed_at].sort().at(-1)!;
    } else
      grouped.set(key, {
        name: sourceLabels[source.name] || "Papildu publiskie dati",
        url: source.url,
        first: source.observed_at,
        last: source.observed_at,
      });
  }
  return [...grouped.values()];
}

function recordDate(value: unknown) {
  const raw = textValue(value);
  if (!raw) return "";
  if (/^\d{4}-\d{2}-\d{2}/.test(raw)) return raw.slice(0, 10);
  const match = raw.match(/^(\d{2})\.(\d{2})\.(\d{4})/);
  return match ? `${match[3]}-${match[2]}-${match[1]}` : "";
}
export function recentRecords(rows: Row[]) {
  const key = (row: Row) =>
    [
      "Liguma_dok_noslegsanas_datums",
      "date_from",
      "proceeding_started_on",
      "Lemuma_datums",
      "assign_date",
      "LigumaNoslegsanasDatums",
      "registered_on",
      "registered",
      "document_date",
      "Registrets",
      "date_to",
    ]
      .map((k) => recordDate(row[k]))
      .find(Boolean) || "";
  return [...rows].sort((a, b) => key(b).localeCompare(key(a)));
}

export type RecordField = ReturnType<typeof visibleFields>[number];

/** A record's field as people read it: a date, an amount, a number or its text. */
export function fieldText(field: RecordField, row: Row) {
  switch (field.format) {
    case "date":
      return date(field.value);
    case "eur":
      return money(numeric(field.value));
    case "money":
      return money(numeric(field.value), textValue(row.currency) || "");
    case "number":
      return number(numeric(field.value), 2);
    default:
      return field.value;
  }
}

/** What the figures of EU projects are not. */
export const projectAmountsNote =
  "Finansējuma un līgumu summas nav faktiskie maksājumi.";
