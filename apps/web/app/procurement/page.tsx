import { BrowseLoading } from "@/components/browse-header";
import { Suspense } from "react";
import ProcurementSearch from "@/components/procurement-search";

export const metadata = {
  title: "Iepirkumi",
  robots: { index: false, follow: true },
};

export default function ProcurementPage() {
  return (
    <Suspense
      fallback={<BrowseLoading title="Iepirkumi" message="Ielādē ierakstus…" />}
    >
      <ProcurementSearch />
    </Suspense>
  );
}
