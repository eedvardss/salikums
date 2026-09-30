import { notFound } from "next/navigation";
import type { Metadata } from "next";
import ProfileView from "@/components/profile";
import type { Profile } from "@/lib/types";
import { quarterSection } from "@/lib/supplemental";
async function getProfile(id: string): Promise<Profile | null> {
  const response = await fetch(
    `${process.env.API_URL || "http://127.0.0.1:8100"}/api/v1/companies/${encodeURIComponent(id)}`,
    { cache: "no-store" },
  );
  if (response.status === 404) return null;
  if (!response.ok) throw new Error("Neizdevās ielādēt uzņēmuma datus.");
  return response.json();
}
export async function generateMetadata({
  params,
}: {
  params: Promise<{ id: string }>;
}): Promise<Metadata> {
  const { id } = await params;
  const data = await getProfile(id).catch(() => null);
  return { title: data?.company.name || "Uzņēmums" };
}
export default async function CompanyPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ section?: string }>;
}) {
  const { id } = await params;
  const data = await getProfile(id);
  if (!data) notFound();
  const { section } = await searchParams;
  const sections = new Set([
    "people",
    "graph",
    "competitors",
    ...(data.company.address ? ["address"] : []),
    ...(data.financials.length ? ["reports"] : []),
    ...(data.taxes.length ||
    data.rating ||
    data.sections.some((s) => s.id === quarterSection && s.rows.length)
      ? ["tax"]
      : []),
    ...(data.sections.some((s) => s.id === "eis_contracts")
      ? ["contracts"]
      : []),
    ...(data.funding_count ? ["funding"] : []),
    ...(data.sections.some(
      (s) =>
        ![quarterSection, "eis_contracts"].includes(s.id) &&
        !(s.id === "eu_projects" && data.funding_count != null),
    )
      ? ["registry"]
      : []),
  ]);
  return (
    <ProfileView
      key={id}
      data={data}
      initialSection={section && sections.has(section) ? section : "people"}
    />
  );
}
