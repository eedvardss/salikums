import type { ReactNode } from "react";

/** Three design studies for the existing landing page, gated by ?variant=. */
export type LandingDesignProps = {
  header: ReactNode;
  search: ReactNode;
  map: ReactNode;
  footer: ReactNode;
  mapHref: string;
  hasQuery: boolean;
};

export type DesignVariant = "editorial" | "focus" | "territory";
