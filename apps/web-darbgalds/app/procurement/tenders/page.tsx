import { Suspense } from "react";
import OpenTenders from "@/components/procurement/open-tenders";
import LoadingFrame from "@/components/workbench/loading-frame";
import { ProcurementSections } from "@/components/workbench/section-links";

export { openTendersMetadata as metadata } from "@shared/routes/page-metadata";

export default function OpenTendersPage() {
  return (
    <Suspense
      fallback={
        <LoadingFrame
          title="Atvērtie konkursi"
          message="Ielādē konkursus…"
          rail={<ProcurementSections current="tenders" />}
        />
      }
    >
      <OpenTenders />
    </Suspense>
  );
}
