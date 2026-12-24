import { Suspense } from "react";
import Contracts from "@/components/procurement/contracts";
import LoadingFrame from "@/components/workbench/loading-frame";
import { ProcurementSections } from "@/components/workbench/section-links";

export { contractsMetadata as metadata } from "@shared/routes/page-metadata";

export default function ProcurementPage() {
  return (
    <Suspense
      fallback={
        <LoadingFrame
          title="Līgumu dokumenti"
          message="Ielādē ierakstus…"
          rail={<ProcurementSections current="contracts" />}
        />
      }
    >
      <Contracts />
    </Suspense>
  );
}
