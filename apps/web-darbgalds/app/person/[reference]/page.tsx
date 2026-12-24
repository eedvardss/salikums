import { cache } from "react";
import { notFound } from "next/navigation";
import type { Metadata } from "next";
import PersonProfile from "@/components/person-profile/person-profile";
import type { PersonOverview } from "@shared/lib/types";
import { fetchApi } from "@shared/lib/api";
import { personsPublished } from "@shared/lib/publication";

/** One backend request per page view: metadata and the page share it. */
const getPerson = cache(
  async (reference: string): Promise<PersonOverview | null> => {
    // Next 16 can preserve escaped path segments in params. Decode once before encoding for the API.
    try {
      reference = decodeURIComponent(reference);
    } catch {
      return null;
    }
    if (
      !/^(officers|members|stockholders|beneficial_owners):\d{11}:[A-Za-z0-9_-]{1,100}$/.test(
        reference,
      )
    )
      return null;
    const response = await fetchApi(`people/${encodeURIComponent(reference)}`);
    if (response.status === 404) return null;
    if (!response.ok) throw new Error("Neizdevās ielādēt personas pārskatu.");
    return response.json();
  },
);
export async function generateMetadata({
  params,
}: {
  params: Promise<{ reference: string }>;
}): Promise<Metadata> {
  const { reference } = await params;
  const data = personsPublished()
    ? await getPerson(reference).catch(() => null)
    : null;
  return {
    title: data?.name || "Personas pārskats",
    robots: { index: false, follow: false },
  };
}
export default async function PersonPage({
  params,
  searchParams,
}: {
  params: Promise<{ reference: string }>;
  searchParams: Promise<{ q?: string | string[] }>;
}) {
  const { reference } = await params;
  const data = await getPerson(reference);
  if (!data) notFound();
  const { q } = await searchParams;
  return (
    <PersonProfile
      key={data.reference}
      data={data}
      searchQuery={typeof q === "string" ? q.slice(0, 200) : ""}
    />
  );
}
