import { Suspense } from "react";
import UniversalSearch from "@/components/universal-search";
export default function Home() {
  return (
    <main id="main" className="home">
      <div className="home-intro">
        <h1>
          Atrodi. Izpēti. Saliec&nbsp;kopā<span>.</span>
        </h1>
        <p className="home-description">
          Uzņēmumi, cilvēki un publiskā nauda vienuviet.
        </p>
      </div>
      <Suspense fallback={<div className="search-skeleton" />}>
        <UniversalSearch />
      </Suspense>
    </main>
  );
}
