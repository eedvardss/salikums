import { Suspense } from "react";
import PlannedProcurements from "@/components/projects/planned-procurements";
import LoadingFrame from "@/components/workbench/loading-frame";
import { ProjectSections } from "@/components/workbench/section-links";

export const metadata = {
  title: "Projekti uzņēmumiem · Iepirkumu plāni",
  robots: { index: false, follow: true },
};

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
