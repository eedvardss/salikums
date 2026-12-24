import { Suspense } from "react";
import { BrowseLoading } from "@/components/browse-header";
import CompanyRankings from "@/components/company-rankings";

export { rankingsMetadata as metadata } from "@shared/routes/page-metadata";

export default function Page() {
  return (
    <Suspense
      fallback={
        <BrowseLoading title="TOP uzņēmumi" message="Ielādē sarakstu…" />
      }
    >
      <CompanyRankings />
    </Suspense>
  );
}
