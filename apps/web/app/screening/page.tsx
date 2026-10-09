import { Suspense } from "react";
import { BrowseLoading } from "@/components/browse-header";
import CompanyScreening from "@/components/company-screening";

export const metadata = {
  title: "Uzņēmumu pārbaude",
  description:
    "Pārbaudi līdz 50 uzņēmumiem vienlaikus: reģistra statuss, gada pārskata rādītāji, PVN, VID reitings un UR ieraksti.",
  robots: { index: false, follow: true },
};

export default function Page() {
  return (
    <Suspense
      fallback={
        <BrowseLoading title="Uzņēmumu pārbaude" message="Ielādē pārbaudi…" />
      }
    >
      <CompanyScreening />
    </Suspense>
  );
}
