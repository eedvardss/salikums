import { date } from "./format.ts";

/** What the date of our copy does not say. */
export const copyDateNote =
  "Kopijas datums nenorāda, kad mainījies katrs ieraksts. Aktuālo informāciju pārbaudi pirmavotā.";

/** How to read the figures and records of a company's profile. */
export const readingNotes = [
  "— nozīmē, ka avotā nav datu; 0 ir publicēta nulle. Individuālie un konsolidētie pārskati netiek summēti. LVL pārskati netiek pārrēķināti EUR.",
  "VID darbinieku vidējais skaits un UR gada pārskata darbinieki ir atšķirīgi rādītāji. Saistība ar uzņēmumu pati par sevi nenorāda uz risku; ieraksta neesamība nav apliecinājums riska neesamībai.",
];

/** The day, or the first and last day, a source's records were copied. */
export function copyDates(source: { first: string; last: string }) {
  const first = date(source.first);
  const last = date(source.last);
  return first === last ? first : `${first} – ${last}`;
}
