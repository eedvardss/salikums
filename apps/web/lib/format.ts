const numberFormats = new Map<number, Intl.NumberFormat>();
export function number(value: number | null | undefined, digits = 0) {
  if (value == null) return "—";
  let format = numberFormats.get(digits);
  if (!format) {
    format = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: digits });
    numberFormats.set(digits, format);
  }
  return format.format(value);
}
/** Short chart label ("1,2 milj.", "350 tūkst.") with fraction digits per scale. */
export function compactNumber(
  value: number,
  [millions, thousands, units]: [number, number, number],
) {
  const size = Math.abs(value);
  return size >= 1e6
    ? `${number(value / 1e6, millions)} milj.`
    : size >= 1e3
      ? `${number(value / 1e3, thousands)} tūkst.`
      : number(value, units);
}
/** Latvian count noun: "one" covers 1, 21, 31… but not 11. */
export const plural = (count: number, one: string, other: string) =>
  count % 10 === 1 && count % 100 !== 11 ? one : other;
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
export const statusLabel = (status: string) =>
  status === "active" ? "Aktīvs" : "Neaktīvs";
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
