import { BrowseLoading } from "@/components/browse-header";
import { Suspense } from "react";
import CompanyDiscovery from "@/components/company-discovery";
export const metadata = {
  title: "Uzņēmumu atlase",
  robots: { index: false, follow: true },
};
export default function Page() {
  return (
    <Suspense
      fallback={<BrowseLoading title="Uzņēmumi" message="Ielādē atlasi…" />}
    >
      <CompanyDiscovery />
    </Suspense>
  );
}
