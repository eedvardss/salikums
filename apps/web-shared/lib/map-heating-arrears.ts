import { asOfLabel } from "./map-water-arrears.ts";

/** Where a Rīga building stands in the dated Rīgas Siltums list of building debts. */
export type HeatingArrears = { provider: string } & (
  | { status: "unavailable" }
  | {
      status: "listed" | "not-listed";
      asOf: string;
      sourceUrl: string;
      checkedAt: string;
      checkOverdue: boolean;
      unplacedRows: number;
    }
);
export type HeatingNote = {
  headline: string;
  caption: string;
  paragraphs: string[];
  sourceUrl?: string;
};

/** Said next to a list the refresh has not been able to check for days; otherwise "". */
export function overdueNote(arrears?: HeatingArrears | null) {
  if (!arrears || arrears.status === "unavailable" || !arrears.checkOverdue)
    return "";
  return `Pārskats pēdējoreiz pārbaudīts ${asOfLabel(arrears.checkedAt.slice(0, 10))}; avotā var būt jaunāks.`;
}

/** Why a Rīga building has no amount: never silence, because silence reads as no debt. */
export function heatingNote(
  arrears?: HeatingArrears | null,
): HeatingNote | null {
  if (!arrears || arrears.status === "listed") return null;
  if (arrears.status === "unavailable")
    return {
      headline: "Dati pašlaik nav pieejami",
      caption: `Siltuma parādi · ${arrears.provider}`,
      paragraphs: [
        "Pārskats par ēku parādiem pašlaik nav ielādēts. Tas nenozīmē, ka parāda nav.",
      ],
    };
  return {
    headline: "Nav atrasta pārskatā — nezināms, nevis 0 €",
    caption: `Siltuma parādi · ${arrears.provider} pārskats uz ${asOfLabel(arrears.asOf)}`,
    paragraphs: [
      "Ēka šajā pārskatā nav atrasta. Tas nenozīmē, ka parāda nav. Pārskatā ir tikai daudzdzīvokļu mājas.",
      arrears.unplacedRows > 0
        ? `Pārskatā ir arī ieraksti, kurus nevarēja droši piesaistīt vienai ēkai (${arrears.unplacedRows}); starp tiem var būt arī šī ēka.`
        : "",
      overdueNote(arrears),
    ].filter(Boolean),
    sourceUrl: arrears.sourceUrl,
  };
}
