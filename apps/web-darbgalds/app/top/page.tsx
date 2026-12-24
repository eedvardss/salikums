import { Suspense } from "react";
import CompanyRankings from "@/components/rankings/company-rankings";
import LoadingFrame from "@/components/workbench/loading-frame";
import { CompanySections } from "@/components/workbench/section-links";

export { rankingsMetadata as metadata } from "@shared/routes/page-metadata";

export default function Page() {
  return (
    <Suspense
      fallback={
        <LoadingFrame
          title="TOP uzņēmumi"
          message="Ielādē sarakstu…"
          rail={<CompanySections current="top" />}
        />
      }
    >
      <CompanyRankings />
    </Suspense>
  );
}
