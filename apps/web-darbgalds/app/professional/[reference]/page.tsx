import ProfessionalProfile from "@/components/professional-profile/professional-profile";
import { loadProfessional } from "@shared/routes/page-data";
import { searchQueryParam } from "@shared/routes/route-params";

export { professionalMetadata as metadata } from "@shared/routes/page-metadata";

export default async function ProfessionalPage({
  params,
  searchParams,
}: {
  params: Promise<{ reference: string }>;
  searchParams: Promise<{ q?: string | string[] }>;
}) {
  const { reference, data } = await loadProfessional((await params).reference);
  return (
    <ProfessionalProfile
      key={reference}
      data={data}
      searchQuery={searchQueryParam((await searchParams).q)}
    />
  );
}
