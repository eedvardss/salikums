export const number = (value: number | null | undefined, digits = 0) =>
  value == null
    ? "—"
    : new Intl.NumberFormat("lv-LV", { maximumFractionDigits: digits }).format(
        value,
      );
export const money = (value: number | null | undefined, currency = "EUR") =>
  value == null
    ? "—"
    : `${number(value, Number.isInteger(value) ? 0 : 2)} ${currency}`;
export const date = (value: string | null | undefined) =>
  !value
    ? "—"
    : /^\d{4}-\d{2}-\d{2}/.test(value)
      ? `${value.slice(8, 10)}.${value.slice(5, 7)}.${value.slice(0, 4)}.`
      : value;
export const reportLabel = (type: string) =>
  ({
    UGP: "Individuālie",
    UKGP: "Konsolidētie",
    individual: "Individuālie",
    consolidated: "Konsolidētie",
    legacy: "Vēsturiskie",
  })[type] || type;
export const position = (value?: string) =>
  value
    ? {
        CHAIR_OF_BOARD: "Valdes priekšsēdētājs",
        MEMBER_OF_BOARD: "Valdes loceklis",
        BOARD_MEMBER: "Valdes loceklis",
        CHAIR_OF_COUNCIL: "Padomes priekšsēdētājs",
        MEMBER_OF_COUNCIL: "Padomes loceklis",
        INDIVIDUALLY: "Tiesības pārstāvēt atsevišķi",
        JOINTLY: "Tiesības pārstāvēt kopīgi",
      }[value] || value
    : "—";
export const fieldLabel = (key: string) =>
  ({
    year: "Gads",
    name: "Nosaukums",
    date: "Datums",
    status: "Statuss",
    amount: "Summa",
    registration_number: "Reģistrācijas numurs",
    registered_on: "Reģistrēts",
    since: "Kopš",
    currency: "Valūta",
    source: "Avots",
    description: "Apraksts",
    turnover: "Apgrozījums",
    profit: "Peļņa",
    assets: "Aktīvi",
    equity: "Pašu kapitāls",
    employees: "Darbinieki",
    cash: "Nauda",
    current_assets: "Apgrozāmie līdzekļi",
    current_liabilities: "Īstermiņa saistības",
    liabilities: "Saistības",
    operating_cash_flow: "Pamatdarbības naudas plūsma",
    investing_cash_flow: "Ieguldīšanas naudas plūsma",
    financing_cash_flow: "Finansēšanas naudas plūsma",
    income: "Peļņas vai zaudējumu aprēķins",
    balance: "Bilance",
    cash_flow: "Naudas plūsma",
  })[key] || key.replaceAll("_", " ");
