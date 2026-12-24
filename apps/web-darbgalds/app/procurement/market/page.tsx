import { Suspense } from "react";
import ProcurementMarket from "@/components/procurement/market";
import LoadingFrame from "@/components/workbench/loading-frame";
import { ProcurementSections } from "@/components/workbench/section-links";

export const metadata = {
  title: "Tirgus · Iepirkumi",
  description:
    "Publisko iepirkumu tirgus pa CPV jomām: līgumi, piegādātāji, pasūtītāji un konkurence.",
};

export default function ProcurementMarketPage() {
  return (
    <Suspense
      fallback={
        <LoadingFrame
          title="Tirgus pa jomām"
          message="Ielādē tirgus pārskatu…"
          rail={<ProcurementSections current="market" />}
        />
      }
    >
      <ProcurementMarket />
    </Suspense>
  );
}
