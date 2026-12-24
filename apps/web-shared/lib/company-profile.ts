import { cache } from "react";
import type { Profile } from "./types";
import { fetchApi } from "./api";

/** One backend request per page view: metadata and the page share it. */
export const getProfile = cache(async (id: string): Promise<Profile | null> => {
  const response = await fetchApi(`companies/${encodeURIComponent(id)}`);
  if (response.status === 404) return null;
  if (!response.ok) throw new Error("Neizdevās ielādēt uzņēmuma datus.");
  return response.json();
});
