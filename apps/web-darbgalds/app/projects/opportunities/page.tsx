import { Suspense } from "react";
import PlannedProcurements from "@/components/projects/planned-procurements";
import LoadingFrame from "@/components/workbench/loading-frame";
import { ProjectSections } from "@/components/workbench/section-links";

export { plannedProcurementsMetadata as metadata } from "@shared/routes/page-metadata";

export default function OpportunitiesPage() {
  return (
    <Suspense
      fallback={
        <LoadingFrame
          title="Plānotie iepirkumi"
          message="Ielādē ierakstus…"
          rail={<ProjectSections current="opportunities" />}
        />
      }
    >
      <PlannedProcurements />
    </Suspense>
  );
}
