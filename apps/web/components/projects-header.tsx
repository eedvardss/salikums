"use client";

import { useSearchParams } from "next/navigation";
import { SectionHeader } from "./section-ui";

/** "Projekti" title with the funded-project and planned-procurement views. */
export default function ProjectsHeader({
  view,
}: {
  view: "overview" | "business";
}) {
  const params = useSearchParams();
  const context = new URLSearchParams();
  const q = params.get("q")?.trim().slice(0, 200);
  const company = params.get("company");
  if (q) context.set("q", q);
  if (company && /^[0-9]{11}$/.test(company)) context.set("company", company);
  const query = context.size ? `?${context}` : "";
  const currentQuery = params.size ? `?${params}` : "";
  return (
    <SectionHeader
      title="Projekti"
      label="Projektu skati"
      tabs={[
        {
          href: `/projects${view === "overview" ? currentQuery : query}`,
          label: "ES fondu projekti",
          current: view === "overview",
        },
        {
          href: `/projects/opportunities${view === "business" ? currentQuery : query}`,
          label: "Plānotie iepirkumi",
          current: view === "business",
        },
      ]}
    >
      ES fondu un Atveseļošanas fonda projekti un to plānotie iepirkumi no CFLA
      atvērtajiem datiem.
    </SectionHeader>
  );
}
