import { Suspense } from "react";
import CompanyDiscovery from "@/components/companies/company-discovery";
import LoadingFrame from "@/components/workbench/loading-frame";
import { CompanySections } from "@/components/workbench/section-links";

export const metadata = {
  title: "Uzņēmumu atlase",
  robots: { index: false, follow: true },
};
export default function Page() {
  return (
    <Suspense
      fallback={
        <LoadingFrame
          title="Uzņēmumi"
          message="Ielādē atlasi…"
          rail={<CompanySections current="companies" />}
        />
      }
    >
      <CompanyDiscovery />
    </Suspense>
  );
}
