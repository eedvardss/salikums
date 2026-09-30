export const discoverySignals = [
  "profitable_3y",
  "turnover_growing",
  "employees_growing",
  "margin_falling",
] as const;
export type DiscoverySignal = (typeof discoverySignals)[number];

/** Saved links may use FastAPI's other boolean encodings; false stays off. */
export function signalValue(value: string | null): string {
  return value && ["1", "true", "on", "yes"].includes(value.toLowerCase())
    ? "1"
    : "";
}

export const signalLabels: Record<DiscoverySignal, string> = {
  profitable_3y: "Peļņa 3 gadus",
  turnover_growing: "Apgrozījums aug",
  employees_growing: "Darbinieki aug",
  margin_falling: "Apgrozījums ↑, marža ↓",
};

export function signalDescription(
  key: DiscoverySignal,
  year: number | null,
): string {
  const period = year
    ? `${year}. gadā pret ${year - 1}. gadu`
    : "izvēlētajā gadā pret iepriekšējo kalendāro gadu";
  return {
    profitable_3y: `Peļņa pēc nodokļa ir pozitīva ${year ? `${year - 2}.–${year}. gada` : "izvēlētā un divu iepriekšējo gadu"} individuālajos EUR pārskatos.`,
    turnover_growing: `Apgrozījums pieaudzis ${period}; iepriekšējā gada apgrozījums nav negatīvs.`,
    employees_growing: `Gada pārskatā norādītais darbinieku skaits pieaudzis ${period}. Tie nav jaunākie VID dati.`,
    margin_falling: `Apgrozījums pieaudzis, bet peļņas pēc nodokļa marža samazinājusies ${period}; abu gadu apgrozījums ir pozitīvs.`,
  }[key];
}
