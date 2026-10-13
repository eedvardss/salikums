"use client";

import { useSearchParams } from "next/navigation";
import { SectionHeader } from "./section-ui";

/** "Iepirkumi" title with the open-tender, contract-document and market views. */
export default function ProcurementHeader({
  view,
}: {
  view: "tenders" | "contracts" | "market";
}) {
  const params = useSearchParams();
  // A company filter carries over: contract party ↔ tender buyer.
  const company = params.get(view === "tenders" ? "buyer" : "company");
  const valid = company && /^[0-9]{11}$/.test(company) ? company : "";
  return (
    <SectionHeader
      title="Iepirkumi"
      label="Iepirkumu skati"
      tabs={[
        {
          href: `/procurement/tenders${valid ? `?buyer=${valid}` : ""}`,
          label: "Atvērtie konkursi",
          current: view === "tenders",
        },
        {
          href: `/procurement${valid ? `?company=${valid}` : ""}`,
          label: "Līgumu dokumenti",
          current: view === "contracts",
        },
        {
          href: "/procurement/market",
          label: "Tirgus pa jomām",
          current: view === "market",
        },
      ]}
    >
      Atvērtie konkursi, noslēgto līgumu dokumenti un tirgus pa CPV jomām no EIS
      un IUB atvērtajiem datiem.
    </SectionHeader>
  );
}
