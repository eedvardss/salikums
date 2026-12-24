import { BrowseLoading } from "@/components/browse-header";
import { Suspense } from "react";
import OpportunitiesSearch from "@/components/opportunities-search";

export { plannedProcurementsMetadata as metadata } from "@shared/routes/page-metadata";

export default function OpportunitiesPage() {
  return (
    <Suspense
      fallback={<BrowseLoading title="Projekti" message="Ielādē ierakstus…" />}
    >
      <OpportunitiesSearch />
    </Suspense>
  );
}
