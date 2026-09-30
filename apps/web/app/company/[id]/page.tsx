import { notFound } from "next/navigation";
import type { Metadata } from "next";
import ProfileView from "@/components/profile";
import type { Profile } from "@/lib/types";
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
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const data = await getProfile(id);
  if (!data) notFound();
  return <ProfileView data={data} />;
}
