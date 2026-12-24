import { notFound } from "next/navigation";
import PersonProfile from "@/components/person-profile/person-profile";
import { getPerson } from "@shared/routes/person-page";
import { searchQueryParam } from "@shared/routes/route-params";

export { generateMetadata } from "@shared/routes/person-page";

export default async function PersonPage({
  params,
  searchParams,
}: {
  params: Promise<{ reference: string }>;
  searchParams: Promise<{ q?: string | string[] }>;
}) {
  const data = await getPerson((await params).reference);
  if (!data) notFound();
  return (
    <PersonProfile
      key={data.reference}
      data={data}
      searchQuery={searchQueryParam((await searchParams).q)}
    />
  );
}
