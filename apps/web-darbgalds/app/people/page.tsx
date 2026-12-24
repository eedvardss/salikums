import { Suspense } from "react";
import { notFound } from "next/navigation";
import type { Metadata } from "next";
import PeopleSearch from "@/components/people-search/people-search";
import LoadingFrame from "@/components/workbench/loading-frame";
import { CompanySections } from "@/components/workbench/section-links";
import { personsPublished } from "@shared/lib/publication";

export const metadata: Metadata = {
  title: "Personu meklēšana",
  description:
    "Meklē personas un apskati to publiskās lomas Latvijas uzņēmumos.",
  robots: { index: false, follow: false },
};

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
