/** Figures for a company's "Iepirkumi" tab that combine several procurement sources. */
import { contractFigures, type ProcurementSource } from "./procurement.ts";
import { eurShort } from "./procurement-extras.ts";
import { number } from "./format.ts";
import { textValue, type Row } from "./supplemental.ts";

/** "2019–2024", one year when both ends match, nothing when either is missing. */
export const yearSpan = (first?: number | null, last?: number | null) =>
  first && last ? (first === last ? `${first}` : `${first}–${last}`) : "";

export type ContractStat = { label: string; value: string; hint?: string };

const contractStat = (
  label: string,
  f: ReturnType<typeof contractFigures>,
): ContractStat => ({
  label,
  value: number(f.count),
  hint:
    f.priced > 0
      ? `kopsumma ${eurShort(f.sum)}${f.priced < f.count ? ", daļai bez EUR summas" : ""}`
      : undefined,
});

/**
 * The EIS contract counts for the tab's key numbers: one figure per contract
 * (amendments replace, never add to, the original), split by the company's role
 * only when it appears both as supplier and as buyer.
 */
export function contractStats(rows: Row[]): ContractStat[] {
  if (!rows.length) return [];
  const asSupplier = contractFigures(
    rows.filter((row) => row.role !== "Pasūtītājs"),
  );
  const asBuyer = contractFigures(
    rows.filter((row) => row.role === "Pasūtītājs"),
  );
  if (asSupplier.count > 0 && asBuyer.count > 0)
    return [
      contractStat("Līgumi kā piegādātājam", asSupplier),
      contractStat("Līgumi kā pasūtītājam", asBuyer),
    ];
  return [
    contractStat(
      asBuyer.count ? "Līgumi kā pasūtītājam" : "Līgumi",
      asBuyer.count ? asBuyer : asSupplier,
    ),
  ];
}

/** Each source once, by key: the last copy wins, the first position stays. */
export function uniqueSources(
  ...lists: (ProcurementSource[] | undefined)[]
): ProcurementSource[] {
  const sources = new Map<string, ProcurementSource>();
  for (const source of lists.flatMap((list) => list || []))
    sources.set(source.key, source);
  return [...sources.values()];
}

/**
 * Stable React keys for EIS contract rows: the company's role and the
 * contract document ID, numbered when a document repeats. A row without an ID
 * falls back to its position.
 */
export function contractRowKeys(rows: Row[]): string[] {
  const seen = new Map<string, number>();
  return rows.map((row, index) => {
    const id = textValue(row.Noslegta_liguma_dok_ID);
    if (!id) return `#${index}`;
    const key = `${textValue(row.role) ?? ""}:${id}`;
    const count = (seen.get(key) ?? 0) + 1;
    seen.set(key, count);
    return count > 1 ? `${key}:${count}` : key;
  });
}
