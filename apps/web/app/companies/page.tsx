import { BrowseLoading } from "@/components/browse-header";
import { Suspense } from "react";
import CompanyDiscovery from "@/components/company-discovery";
export { companiesMetadata as metadata } from "@shared/routes/page-metadata";
export default function Page() {
  return (
    <Suspense
      fallback={<BrowseLoading title="Uzņēmumi" message="Ielādē atlasi…" />}
    >
      <CompanyDiscovery />
    </Suspense>
  );
}
