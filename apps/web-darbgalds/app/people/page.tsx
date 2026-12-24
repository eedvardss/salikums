import { Suspense } from "react";
import { notFound } from "next/navigation";
import PeopleSearch from "@/components/people-search/people-search";
import LoadingFrame from "@/components/workbench/loading-frame";
import { CompanySections } from "@/components/workbench/section-links";
import { personsPublished } from "@shared/lib/publication";

export { peopleMetadata as metadata } from "@shared/routes/page-metadata";

export default function PeoplePage() {
  // Company-only mode: person search does not exist.
  if (!personsPublished()) notFound();
  return (
    <Suspense
      fallback={
        <LoadingFrame
          title="Personas"
          message="Ielādē meklēšanu…"
          rail={<CompanySections current="people" />}
        />
      }
    >
      <PeopleSearch />
    </Suspense>
  );
}
