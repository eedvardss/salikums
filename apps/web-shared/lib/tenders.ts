/** The wording of one open tender. */
import { date } from "./format.ts";
import { cpvText, type OpenTender } from "./procurement.ts";
import type { TextFact } from "./text-facts.ts";

/** Some buyers publish titles in lower case. */
export const tenderTitle = (item: OpenTender) =>
  item.title.charAt(0).toLocaleUpperCase("lv") + item.title.slice(1);

/** The published fields of the procedure. */
export function tenderFacts(item: OpenTender): TextFact[] {
  return [
    ["Procedūra", item.procedure],
    ["Regulējums", item.legal_framework],
    ["Priekšmets", item.subject_type],
    ["Izsludināts", item.published_on && date(item.published_on)],
    [
      "Termiņš grozīts",
      item.deadline_changed_on && date(item.deadline_changed_on),
    ],
    ["Iepirkuma numurs", item.reference],
    ["CPV", item.cpv && cpvText(item.cpv)],
    ["Papildu CPV", item.cpv_additional.map(cpvText).join("; ")],
  ];
}
