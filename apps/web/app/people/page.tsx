import { Suspense } from "react";
import type { Metadata } from "next";
import PersonSearch from "@/components/person-search";

export const metadata: Metadata = {
  title: "Personu meklēšana",
  description:
    "Meklē personas un apskati to publiskās lomas Latvijas uzņēmumos.",
  robots: { index: false, follow: false },
};

export default function PeoplePage() {
  return (
    <main id="main" className="home people-home">
      <div className="home-intro">
        <h1>
          Personas<span>.</span>
        </h1>
        <p className="home-description">
          Uzņēmumu lomas, profesionālā darbība un kvalifikācija.
        </p>
      </div>
      <Suspense fallback={<div className="search-skeleton" />}>
        <PersonSearch />
      </Suspense>
    </main>
  );
}
