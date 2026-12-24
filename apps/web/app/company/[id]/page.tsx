import { notFound } from "next/navigation";
import ProfileView from "@/components/profile";
import { companyTopics } from "@shared/lib/company-topics";
import { companyMetadata, getProfile } from "@shared/lib/company-profile";

export const generateMetadata = companyMetadata;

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
  const known = companyTopics(data).some(([key]) => key === section);
  return (
    <ProfileView
      key={id}
      data={data}
      initialSection={known ? section : undefined}
    />
  );
}
