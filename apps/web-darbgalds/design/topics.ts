import dynamic from "next/dynamic";
import styles from "@/components/company/topic.module.css";

/** The topics this site lays out in its own way. */
export { default as CompanyTaxes } from "@/components/company-taxes";
export { ReportTable } from "@/components/company-profile/report-table";
export { default as RegistryView } from "@/components/registry-view";
export const CompanyRecords = dynamic(
  () => import("@/components/company-records"),
);
export const CompanyConstruction = dynamic(
  () => import("@/components/company-construction"),
);

export const loadingClass = styles.loading;
