import type { ReactNode } from "react";
import { date, number } from "@shared/lib/format";
import {
  countdown,
  tenderValue,
  type OpenTender,
} from "@shared/lib/procurement";
import { tenderFacts, tenderTitle } from "@shared/lib/tenders";
import Facts from "../facts";
import { TenderBuyer, tenderLinks } from "../procurement/tender-row";
import Preview from "./preview";

/** The marked tender: when it closes, who buys, for how much. */
export default function TenderPreview({
  item,
  reason,
}: {
  item: OpenTender;
  /** Why it is listed, for a company's matching tenders. */
  reason?: ReactNode;
}) {
  const value = tenderValue(item.value);
  return (
    <Preview
      title={tenderTitle(item)}
      note={reason && <p>{reason}</p>}
      links={tenderLinks(item)}
    >
      <Facts
        facts={[
          [
            "Termiņš",
            `${date(item.deadline_date)} plkst. ${item.deadline_time} (${countdown(item.days_left)})`,
          ],
          ["Pasūtītājs", <TenderBuyer key="buyer" item={item} />],
          [
            "Līgumcena",
            value ? `${value.text} (${value.label})` : "Nav publicēta",
          ],
          ["Daļas", item.lot_count && number(item.lot_count)],
          ...tenderFacts(item),
        ]}
      />
    </Preview>
  );
}
