import { BrowseLoading } from "@/components/browse-header";
import { Suspense } from "react";
import OpenTenders from "@/components/open-tenders";

export const metadata = {
  title: "Atvērtie konkursi · Iepirkumi",
  robots: { index: false, follow: true },
};

export default function OpenTendersPage() {
  return (
    <Suspense
      fallback={<BrowseLoading title="Iepirkumi" message="Ielādē konkursus…" />}
    >
      <OpenTenders />
    </Suspense>
  );
}
