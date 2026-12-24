import FundingProject from "@/components/funding-project";
import { loadProject } from "@shared/routes/page-data";

export { projectMetadata as metadata } from "@shared/routes/page-metadata";

export default async function Page({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return <FundingProject initial={await loadProject((await params).id)} />;
}
