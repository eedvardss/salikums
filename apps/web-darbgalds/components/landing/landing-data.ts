import { fetchApi } from "@shared/lib/api";
import type { RankingResult } from "@shared/lib/rankings";

/** Live counts on the landing pages; null when a source does not answer. */
export type LandingFigures = {
  companies: number | null;
  /** When the company register copy was published, ISO. */
  snapshot: string | null;
  openTenders: number | null;
  projects: number | null;
};

async function read<T>(path: string): Promise<T | null> {
  try {
    const response = await fetchApi(path);
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}

export async function landingFigures(): Promise<LandingFigures> {
  const [health, tenders, projects] = await Promise.all([
    read<{ companies: number; snapshot_at: string }>("health"),
    read<{ available: boolean; total: number }>("procurement/tenders?limit=1"),
    read<{ total: number }>("funding?limit=1"),
  ]);
  return {
    companies: health?.companies ?? null,
    snapshot: health?.snapshot_at ?? null,
    openTenders: tenders?.available ? tenders.total : null,
    projects: projects?.total ?? null,
  };
}

/** The largest companies by turnover, as the ranking page lists them. */
export const largestCompanies = (limit: number) =>
  read<RankingResult>(`rankings?limit=${limit}`);
