import { BrowseLoading } from "@/components/browse-header";
import { Suspense } from "react";
import ProcurementSearch from "@/components/procurement-search";

export { contractsMetadata as metadata } from "@shared/routes/page-metadata";

export default function ProcurementPage() {
  return (
    <Suspense
      fallback={<BrowseLoading title="Iepirkumi" message="Ielādē ierakstus…" />}
    >
      <ProcurementSearch />
    </Suspense>
  );
}
