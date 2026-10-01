import type { ReactNode } from "react";

/** Design studies for the existing landing page, gated by ?variant=. */
export type LandingDesignProps = {
  header: ReactNode;
  search: ReactNode;
  map: ReactNode;
  footer: ReactNode;
  mapHref: string;
  hasQuery: boolean;
};

export type DesignVariant =
  | "editorial"
  | "focus"
  | "territory"
  | "focus-light"
  | "focus-register"
  | "focus-night"
  | "focus-amber"
  | "focus-linen"
  | "focus-pine"
  | "focus-white"
  | "focus-black"
  | "focus-glass";
