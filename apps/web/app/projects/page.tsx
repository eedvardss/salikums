import { BrowseLoading } from "@/components/browse-header";
import { Suspense } from "react";
import FundingSearch from "@/components/funding-search";
export const metadata = {
  title: "Projekti",
  robots: { index: false, follow: true },
};
export default function Page() {
  return (
    <Suspense
      fallback={<BrowseLoading title="Projekti" message="Ielādē projektus…" />}
    >
      <FundingSearch />
    </Suspense>
  );
}
