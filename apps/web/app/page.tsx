import { Suspense } from "react";
import Search from "@/components/search";
export default function Home() {
  return (
    <main id="main" className="home">
      <div className="home-intro">
        <h1>
          Latvijas uzņēmumu dati<span>.</span>
        </h1>
        <p className="home-description">
          Rekvizīti, finanšu pārskati un uzņēmumu saistības.
        </p>
      </div>
      <Suspense fallback={<div className="search-skeleton" />}>
        <Search />
      </Suspense>
    </main>
  );
}
