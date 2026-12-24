import { date } from "@shared/lib/format";
import Facts from "../facts";
import { PlanRecipient, planFacts, planLinks } from "../projects/plan-row";
import type { Plan } from "../projects/planned-procurements";
import Preview from "./preview";

/** The marked plan entry: when it should be announced and by which project. */
export default function PlanPreview({ item }: { item: Plan }) {
  return (
    <Preview
      title={item.subject}
      open={
        item.project
          ? { href: `/projects/${item.project.id}`, label: "Atvērt projektu" }
          : undefined
      }
      links={planLinks(item)}
    >
      <Facts
        facts={[
          [
            "Plānots izsludināt",
            item.planned_on ? date(item.planned_on) : "Datums nav norādīts",
          ],
          ["Projekts", item.project?.name],
          [
            "Saņēmējs",
            item.project?.recipient && <PlanRecipient item={item} />,
          ],
          ["Atbilstība", item.match_reason],
          ...planFacts(item),
        ]}
      />
    </Preview>
  );
}
