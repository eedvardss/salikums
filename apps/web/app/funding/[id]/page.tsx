import { notFound } from "next/navigation";
import FundingProject from "@/components/funding-project";
export const metadata = {
  title: "Finansējuma projekts",
  robots: { index: false, follow: true },
};
export default async function Page({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  if (!/^[a-f0-9]{24}$/.test(id)) notFound();
  const response = await fetch(
    `${process.env.API_URL || "http://127.0.0.1:8100"}/api/v1/funding/${id}`,
    { cache: "no-store" },
  );
  if (response.status === 404) notFound();
  if (!response.ok) throw Error("Neizdevās ielādēt projektu.");
  return <FundingProject initial={await response.json()} />;
}
