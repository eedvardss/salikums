import BrowseHeader from "@/components/browse-header";
import { Suspense } from "react";
import FundingSearch from "@/components/funding-search";
export const metadata = {
  title: "Projekti",
  robots: { index: false, follow: true },
};
export default function Page() {
  return (
    <Suspense
      fallback={
        <main id="main" className="browse-page">
          <BrowseHeader title="Projekti" />
          <p role="status">Ielādē projektus…</p>
        </main>
      }
    >
      <FundingSearch />
    </Suspense>
  );
}
