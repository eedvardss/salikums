import {
  contractAmount,
  contractFacts,
  contractHref,
} from "@shared/lib/contracts";
import {
  contractParties,
  type ProcurementOccurrence,
} from "@shared/lib/procurement";
import Facts from "../facts";
import { contractLinks, PartyLink } from "../procurement/contract-row";
import Preview from "./preview";

/** The marked contract document with every published field. */
export default function ContractPreview({
  item,
}: {
  item: ProcurementOccurrence;
}) {
  const { buyer, supplier } = contractParties(item);
  return (
    <Preview
      title={item.title || "Iepirkuma dokuments"}
      open={{ href: contractHref(item), label: "Dokumentu vēsture" }}
      links={contractLinks(item)}
    >
      <Facts
        facts={[
          ["Summa", contractAmount(item) ?? "Nav norādīta"],
          ["Pasūtītājs", <PartyLink key="buyer" company={buyer} />],
          ["Piegādātājs", <PartyLink key="supplier" company={supplier} />],
          ...contractFacts(item),
        ]}
      />
    </Preview>
  );
}
