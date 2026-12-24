import { notFound } from "next/navigation";
import ProjectPage from "@/components/projects/project-page";
import { fetchApi } from "@shared/lib/api";
export const metadata = {
  title: "Finansējuma projekts",
  robots: { index: false, follow: true },
};
export default async function Page({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  if (!/^[a-f0-9]{24}$/.test(id)) notFound();
  const response = await fetchApi(`funding/${id}`);
  if (response.status === 404) notFound();
  if (!response.ok) throw Error("Neizdevās ielādēt projektu.");
  return <ProjectPage initial={await response.json()} />;
}
