import { Suspense } from "react";
import Landing from "@/components/landing";
import UniversalSearch from "@/components/universal-search";
import { personsPublished } from "@shared/lib/publication";

export default async function Home({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { variant } = await searchParams;
  if (variant !== "classic")
    return (
      <Suspense>
        <Landing />
      </Suspense>
    );
  return (
    <main id="main" className="home">
      <div className="home-intro">
        <h1>
          Atrodi. Izpēti. Saliec&nbsp;kopā<span>.</span>
        </h1>
        <p className="home-description">
          {personsPublished()
            ? "Uzņēmumi, cilvēki un publiskā nauda vienuviet."
            : "Uzņēmumi un publiskā nauda vienuviet."}
        </p>
      </div>
      <Suspense fallback={<div className="search-skeleton" />}>
        <UniversalSearch />
      </Suspense>
    </main>
  );
}
