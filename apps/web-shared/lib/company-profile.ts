import { cache } from "react";
import type { Metadata } from "next";
import type { Profile } from "./types";
import { isNaturalPersonForm } from "./company-title";
import { fetchApi } from "./api";

/** One backend request per page view: metadata and the page share it. */
export const getProfile = cache(async (id: string): Promise<Profile | null> => {
  const response = await fetchApi(`companies/${encodeURIComponent(id)}`);
  if (response.status === 404) return null;
  if (!response.ok) throw new Error("Neizdevās ielādēt uzņēmuma datus.");
  return response.json();
});

export async function companyMetadata({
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
