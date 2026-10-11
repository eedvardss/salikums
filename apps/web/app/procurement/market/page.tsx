import { BrowseLoading } from "@/components/browse-header";
import { Suspense } from "react";
import ProcurementMarket from "@/components/procurement-market";

export const metadata = {
  title: "Tirgus · Iepirkumi",
  description:
    "Publisko iepirkumu tirgus pa CPV jomām: līgumi, piegādātāji, pasūtītāji un konkurence.",
};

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
