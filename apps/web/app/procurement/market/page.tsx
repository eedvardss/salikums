import { BrowseLoading } from "@/components/browse-header";
import { Suspense } from "react";
import ProcurementMarket from "@/components/procurement-market";

export { procurementMarketMetadata as metadata } from "@shared/routes/page-metadata";

export default function ProcurementMarketPage() {
  return (
    <Suspense
      fallback={
        <BrowseLoading title="Iepirkumi" message="Ielādē tirgus pārskatu…" />
      }
    >
      <ProcurementMarket />
    </Suspense>
  );
}
