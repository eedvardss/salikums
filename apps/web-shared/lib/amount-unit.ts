import { number } from "./format.ts";

/** How a table of money prints its figures: one unit for all of them. */
export type AmountUnit = {
  /** "EUR" or "Tūkst. EUR", for the table's heading. */
  label: (currency: string) => string;
  text: (value: number | null) => string;
};

const oneDigit = new Intl.NumberFormat("lv-LV", {
  maximumSignificantDigits: 1,
});

/** Whole numbers, except that an amount too small for one keeps a digit: only a real zero reads "0". */
const rounded = (value: number) =>
  value !== 0 && Math.abs(value) < 0.5 ? oneDigit.format(value) : number(value);

const inUnitsOf = (size: number, prefix: string): AmountUnit => ({
  label: (currency) => `${prefix}${currency}`,
  text: (value) => (value == null ? "—" : rounded(value / size)),
});

const whole = inUnitsOf(1, "");
const thousands = inUnitsOf(1000, "Tūkst. ");

/** Thousands once a figure reaches a million; smaller companies are shown to the euro. */
export function amountUnit(amounts: (number | null)[]): AmountUnit {
  return amounts.some((amount) => Math.abs(amount ?? 0) >= 1e6)
    ? thousands
    : whole;
}
