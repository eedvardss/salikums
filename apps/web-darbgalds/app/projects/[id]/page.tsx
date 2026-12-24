import ProjectPage from "@/components/projects/project-page";
import { loadProject } from "@shared/routes/page-data";

export { projectMetadata as metadata } from "@shared/routes/page-metadata";

export default async function Page({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return <ProjectPage initial={await loadProject((await params).id)} />;
}
