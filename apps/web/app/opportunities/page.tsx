import BrowseHeader from "@/components/browse-header";
import { Suspense } from "react";
import OpportunitiesSearch from "@/components/opportunities-search";

export const metadata = {
  title: "Projekti uzņēmumiem · Iepirkumu plāni",
  robots: { index: false, follow: true },
};

export default function OpportunitiesPage() {
  return (
    <Suspense
      fallback={
        <main id="main" className="browse-page">
          <BrowseHeader title="Projekti" />
          <p role="status">Ielādē ierakstus…</p>
        </main>
      }
    >
      <OpportunitiesSearch />
    </Suspense>
  );
}
