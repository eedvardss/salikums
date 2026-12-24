import { BrowseLoading } from "@/components/browse-header";
import { Suspense } from "react";
import FundingSearch from "@/components/funding-search";
export { projectsMetadata as metadata } from "@shared/routes/page-metadata";
export default function Page() {
  return (
    <Suspense
      fallback={<BrowseLoading title="Projekti" message="Ielādē projektus…" />}
    >
      <FundingSearch />
    </Suspense>
  );
}
