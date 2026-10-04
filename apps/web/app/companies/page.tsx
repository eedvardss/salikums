import BrowseHeader from "@/components/browse-header";
import { Suspense } from "react";
import CompanyDiscovery from "@/components/company-discovery";
export const metadata = {
  title: "Uzņēmumu atlase",
  robots: { index: false, follow: true },
};
export default function Page() {
  return (
    <Suspense
      fallback={
        <main id="main" className="browse-page">
          <BrowseHeader title="Uzņēmumi" />
          <p role="status">Ielādē atlasi…</p>
        </main>
      }
    >
      <CompanyDiscovery />
    </Suspense>
  );
}
