import { cache } from "react";
import { notFound } from "next/navigation";
import type { Metadata } from "next";
import ProfileView from "@/components/profile";
import type { Profile } from "@shared/lib/types";
import { companyTopics } from "@shared/lib/company-topics";
import { isNaturalPersonForm } from "@shared/lib/company-title";
import { fetchApi } from "@shared/lib/api";
/** One backend request per page view: metadata and the page share it. */
const getProfile = cache(async (id: string): Promise<Profile | null> => {
  const response = await fetchApi(`companies/${encodeURIComponent(id)}`);
  if (response.status === 404) return null;
  if (!response.ok) throw new Error("Neizdevās ielādēt uzņēmuma datus.");
  return response.json();
});
export async function generateMetadata({
  params,
}: {
  params: Promise<{ id: string }>;
}): Promise<Metadata> {
  const { id } = await params;
  const data = await getProfile(id).catch(() => null);
  return {
    title: data?.company.name || "Uzņēmums",
    // An individual merchant's profile is a natural person's page.
    ...(isNaturalPersonForm(data?.company.legal_form)
      ? { robots: { index: false, follow: false } }
      : {}),
  };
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
  return (
    <ProfileView
      key={id}
      data={data}
      initialSection={
        section && companyTopics(data).some(([key]) => key === section)
          ? section
          : "people"
      }
    />
  );
}
