import { Suspense } from "react";
import Projects from "@/components/projects/projects";
import LoadingFrame from "@/components/workbench/loading-frame";
import { ProjectSections } from "@/components/workbench/section-links";
export { projectsMetadata as metadata } from "@shared/routes/page-metadata";
export default function Page() {
  return (
    <Suspense
      fallback={
        <LoadingFrame
          title="ES fondu projekti"
          message="Ielādē projektus…"
          rail={<ProjectSections current="projects" />}
        />
      }
    >
      <Projects />
    </Suspense>
  );
}
