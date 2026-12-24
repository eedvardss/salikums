import type { Metadata } from "next";
import CompanyComparison from "@/components/company-comparison/company-comparison";
import { loadComparison } from "@shared/lib/load-comparison";

export const metadata: Metadata = {
  title: "Uzņēmumu salīdzinājums",
  robots: { index: false, follow: true },
};

export default async function ComparePage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { key, ...comparison } = await loadComparison(await searchParams);
  return <CompanyComparison key={key} {...comparison} />;
}
