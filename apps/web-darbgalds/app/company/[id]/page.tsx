import { notFound } from "next/navigation";
import type { Metadata } from "next";
import CompanyPage from "@/components/company/company-page";
import { companyTopics } from "@shared/lib/company-topics";
import { isNaturalPersonForm } from "@shared/lib/company-title";
import { getProfile } from "@shared/lib/company-profile";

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
export default async function Page({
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
  const known = companyTopics(data).some(([key]) => key === section);
  return (
    <CompanyPage key={id} data={data} section={known ? section : undefined} />
  );
}
