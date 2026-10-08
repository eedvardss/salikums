import { BrowseLoading } from "@/components/browse-header";
import { Suspense } from "react";
import OpportunitiesSearch from "@/components/opportunities-search";

export const metadata = {
  title: "Projekti uzņēmumiem · Iepirkumu plāni",
  robots: { index: false, follow: true },
};

export default function OpportunitiesPage() {
  return (
    <Suspense
      fallback={<BrowseLoading title="Projekti" message="Ielādē ierakstus…" />}
    >
      <OpportunitiesSearch />
    </Suspense>
  );
}
