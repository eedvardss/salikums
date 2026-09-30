import { notFound } from "next/navigation";
import type { Metadata } from "next";
import ProfessionalProfile from "@/components/professional-profile";
import type { ProfessionalOverview } from "@/lib/professional";

export const metadata: Metadata = {
  title: "Profesionālais pārskats",
  robots: { index: false, follow: false },
};

export default async function ProfessionalPage({
  params,
  searchParams,
}: {
  params: Promise<{ reference: string }>;
  searchParams: Promise<{ q?: string | string[] }>;
}) {
  let { reference } = await params;
  try {
    reference = decodeURIComponent(reference);
  } catch {
    notFound();
  }
  if (
    !/^(?:bis:(?:specialist|inspector|energy)|lzra:auditor|lmb:surveyor|lad:livestock|vid:accountant):[^\s/\\]{1,150}$/.test(
      reference,
    )
  )
    notFound();
  const response = await fetch(
    `${process.env.API_URL || "http://127.0.0.1:8100"}/api/v1/professionals/${encodeURIComponent(reference)}?limit=10`,
    { cache: "no-store" },
  );
  if (response.status === 404) notFound();
  if (!response.ok) throw new Error("Neizdevās ielādēt profesionālo pārskatu.");
  const data: ProfessionalOverview = await response.json();
  const { q } = await searchParams;
  return (
    <ProfessionalProfile
      key={reference}
      data={data}
      searchQuery={typeof q === "string" ? q.slice(0, 200) : ""}
    />
  );
}
