import { cache } from "react";
import type { Metadata } from "next";
import { fetchApi } from "../lib/api";
import { personsPublished } from "../lib/publication";
import type { PersonOverview } from "../lib/types";
import { personMetadata } from "./page-metadata";
import { decodeSegment } from "./route-params";

const REFERENCE =
  /^(officers|members|stockholders|beneficial_owners):\d{11}:[A-Za-z0-9_-]{1,100}$/;

/** One backend request per page view: metadata and the page share it. */
export const getPerson = cache(
  async (segment: string): Promise<PersonOverview | null> => {
    const reference = decodeSegment(segment);
    if (!reference || !REFERENCE.test(reference)) return null;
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
  return personMetadata(data?.name);
}
