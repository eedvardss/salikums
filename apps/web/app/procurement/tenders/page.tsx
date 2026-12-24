import { BrowseLoading } from "@/components/browse-header";
import { Suspense } from "react";
import OpenTenders from "@/components/open-tenders";

export { openTendersMetadata as metadata } from "@shared/routes/page-metadata";

export default function OpenTendersPage() {
  return (
    <Suspense
      fallback={<BrowseLoading title="Iepirkumi" message="Ielādē konkursus…" />}
    >
      <OpenTenders />
    </Suspense>
  );
}
