import { Suspense } from "react";
import Contracts from "@/components/procurement/contracts";
import LoadingFrame from "@/components/workbench/loading-frame";
import { ProcurementSections } from "@/components/workbench/section-links";

export const metadata = {
  title: "Iepirkumi",
  robots: { index: false, follow: true },
};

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
