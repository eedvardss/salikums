/** Figures for the printed company report that need more than formatting. */
import { number, plural } from "./format.ts";

type Row = Record<string, unknown>;
export type ProcurementSide = {
  /** Distinct contract documents (a contract with several lots counts once). */
  contracts: number;
  /** Sum of current EUR contract values; null when no row states one. */
  eur: number | null;
  /** Contracts without a stated EUR value, left out of the sum. */
  unvalued: number;
};
export type ProcurementTotals = {
  supplier: ProcurementSide;
  buyer: ProcurementSide;
};

const text = (value: unknown) => String(value ?? "").trim();

/** EIS contract rows split by the company's role; nothing is converted or guessed. */
export function procurementTotals(rows: readonly Row[]): ProcurementTotals {
  const side = (role: string): ProcurementSide => {
    const seen = new Map<string, number | null>();
    for (const row of rows) {
      if (row.role !== role) continue;
      const key =
        text(row.Noslegta_liguma_dok_ID) ||
        text(row.Saistita_liguma_ID) ||
        `${text(row.Iepirkuma_ID)}:${text(row.Iepirkuma_dalas_nr)}`;
      const value = Number(text(row.Aktuala_liguma_summa));
      const eur =
        text(row.Aktuala_liguma_summas_valuta) === "EUR" &&
        text(row.Aktuala_liguma_summa) !== "" &&
        Number.isFinite(value)
          ? value
          : null;
      if (!seen.has(key) || (seen.get(key) === null && eur !== null))
        seen.set(key, eur);
    }
    const values = [...seen.values()].filter((v): v is number => v !== null);
    return {
      contracts: seen.size,
      eur: values.length ? values.reduce((a, b) => a + b, 0) : null,
      unvalued: seen.size - values.length,
    };
  };
  return { supplier: side("Piegādātājs"), buyer: side("Pasūtītājs") };
}

export const contractsText = (side: ProcurementSide) =>
  `${number(side.contracts)} ${plural(side.contracts, "līgums", "līgumi")}`;

/** Bars for a small chart: x/width per point and a height scaled around zero. */
export function barGeometry(
  values: readonly (number | null)[],
  width: number,
  height: number,
) {
  const known = values.filter((v): v is number => v != null);
  const max = Math.max(0, ...known),
    min = Math.min(0, ...known),
    span = max - min || 1,
    zero = (max / span) * height,
    slot = width / Math.max(values.length, 1),
    bar = Math.min(slot * 0.7, 22);
  return {
    zero,
    bars: values.map((value, index) => {
      if (value == null) return null;
      const h = Math.max(Math.abs(value / span) * height, value === 0 ? 0 : 1);
      return {
        x: index * slot + (slot - bar) / 2,
        width: bar,
        y: value >= 0 ? zero - h : zero,
        height: h,
        negative: value < 0,
      };
    }),
  };
}
