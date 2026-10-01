import { Suspense } from "react";
import UniversalSearch from "@/components/universal-search";
export default async function Home({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  // Three complete design directions on the existing route, for local comparison.
  if (process.env.NODE_ENV !== "production") {
    const { variant } = await searchParams;
    if (
      typeof variant === "string" &&
      [
        "editorial",
        "focus",
        "territory",
        "focus-light",
        "focus-register",
        "focus-night",
        "focus-amber",
        "focus-linen",
        "focus-pine",
      ].includes(variant)
    ) {
      const { default: LandingPrototype } =
        await import("@/components/landing-prototype");
      return (
        <Suspense>
          <LandingPrototype />
        </Suspense>
      );
    }
  }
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
