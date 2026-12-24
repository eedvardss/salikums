import type { ComponentProps } from "react";
import dynamic from "next/dynamic";
import { Taxes } from "@/components/supplemental-sections";

/** The topics this site lays out in its own way. */
export { ReportTable } from "@/components/company-profile/report-table";
export { default as RegistryView } from "@/components/registry-view";
export const CompanyRecords = dynamic(
  () => import("@/components/company-records"),
);
export const CompanyConstruction = dynamic(
  () => import("@/components/company-construction"),
);

export function CompanyTaxes(props: ComponentProps<typeof Taxes>) {
  return (
    <>
      <h2 className="sr-only">Nodokļi un nodarbinātība</h2>
      <Taxes {...props} />
    </>
  );
}

export const loadingClass = "centrs-panel-loading";
