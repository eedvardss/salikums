import { Suspense } from "react";
import OpportunitiesSearch from "@/components/opportunities-search";

export const metadata = {
  title: "Iepirkumu plāni",
  robots: { index: false, follow: true },
};

export default function OpportunitiesPage() {
  return (
    <Suspense
      fallback={
        <main id="main" className="browse-page">
          <h1>Iepirkumu plāni</h1>
          <p role="status">Ielādē ierakstus…</p>
        </main>
      }
    >
      <OpportunitiesSearch />
    </Suspense>
  );
}
