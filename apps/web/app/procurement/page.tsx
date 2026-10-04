import BrowseHeader from "@/components/browse-header";
import { Suspense } from "react";
import ProcurementSearch from "@/components/procurement-search";

export const metadata = {
  title: "Iepirkumi",
  robots: { index: false, follow: true },
};

export default function ProcurementPage() {
  return (
    <Suspense
      fallback={
        <main id="main" className="browse-page">
          <BrowseHeader title="Iepirkumi" />
          <p role="status">Ielādē ierakstus…</p>
        </main>
      }
    >
      <ProcurementSearch />
    </Suspense>
  );
}
