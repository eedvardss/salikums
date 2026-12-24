import { notFound } from "next/navigation";
import { fetchApi } from "../lib/api";
import type { ProfessionalOverview } from "../lib/professional";
import type { Profile } from "../lib/types";
import { decodeSegment } from "./route-params";

/** What a page opens with: an unknown reference is "not found", any other failure an error. */
async function load(path: string, failure: string) {
  const response = await fetchApi(path);
  if (response.status === 404) notFound();
  if (!response.ok) throw new Error(failure);
  return response.json();
}

const PROFESSIONAL =
  /^(?:bis:(?:specialist|inspector|energy)|lzra:auditor|lmb:surveyor|lad:livestock|vid:accountant):[^\s/\\]{1,150}$/;

export async function loadProfessional(
  segment: string,
): Promise<{ reference: string; data: ProfessionalOverview }> {
  const reference = decodeSegment(segment);
  if (!reference || !PROFESSIONAL.test(reference)) notFound();
  const data = await load(
    `professionals/${encodeURIComponent(reference)}?limit=10`,
    "Neizdevās ielādēt profesionālo pārskatu.",
  );
  return { reference, data };
}

export async function loadContractHistory(segment: string) {
  const reference = decodeSegment(segment);
  if (
    !reference ||
    !/^[0-9]{11}:[A-Za-z0-9_-]+:[0-9]+$/.test(reference) ||
    reference.length > 200
  )
    notFound();
  return load(
    `procurement/contracts/${encodeURIComponent(reference)}`,
    "Neizdevās ielādēt dokumentu vēsturi.",
  );
}

export async function loadProject(id: string) {
  if (!/^[a-f0-9]{24}$/.test(id)) notFound();
  return load(`funding/${id}`, "Neizdevās ielādēt projektu.");
}

/** The list of sources with their copy dates; null while it cannot be read. */
export async function loadSources() {
  const response = await fetchApi("sources").catch(() => null);
  if (!response?.ok) return null;
  return (await response.json()) as {
    sources: Profile["sources"];
    snapshot_at: string;
  };
}
