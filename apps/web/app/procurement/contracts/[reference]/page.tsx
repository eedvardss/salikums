import { notFound } from "next/navigation";
import ContractHistoryView from "@/components/contract-history";

export const metadata = {
  title: "Iepirkuma dokumentu vēsture",
  robots: { index: false, follow: true },
};

export default async function ContractHistoryPage({
  params,
}: {
  params: Promise<{ reference: string }>;
}) {
  const { reference: segment } = await params;
  let reference: string;
  try {
    // Next 16 may preserve escaped route segments, as on the person routes.
    reference = decodeURIComponent(segment);
  } catch {
    notFound();
  }
  if (
    !/^[0-9]{11}:[A-Za-z0-9_-]+:[0-9]+$/.test(reference) ||
    reference.length > 200
  )
    notFound();
  const response = await fetch(
    `${process.env.API_URL || "http://127.0.0.1:8100"}/api/v1/procurement/contracts/${encodeURIComponent(reference)}`,
    { cache: "no-store" },
  );
  if (response.status === 404) notFound();
  if (!response.ok) throw Error("Neizdevās ielādēt dokumentu vēsturi.");
  return <ContractHistoryView initial={await response.json()} />;
}
