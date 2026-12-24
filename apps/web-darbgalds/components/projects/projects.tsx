"use client";
import { useSearchParams } from "next/navigation";
import FundingOverview from "./funding-overview";
import ProjectSearch from "./project-search";

/** /projects: the searchable list, or the funding overview with ?view=overview. */
export default function Projects() {
  return useSearchParams().get("view") === "overview" ? (
    <FundingOverview />
  ) : (
    <ProjectSearch />
  );
}
