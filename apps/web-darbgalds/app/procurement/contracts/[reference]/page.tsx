import ContractHistoryView from "@/components/procurement/contract-history";
import { loadContractHistory } from "@shared/routes/page-data";

export { contractHistoryMetadata as metadata } from "@shared/routes/page-metadata";

export default async function ContractHistoryPage({
  params,
}: {
  params: Promise<{ reference: string }>;
}) {
  const { reference } = await params;
  return <ContractHistoryView initial={await loadContractHistory(reference)} />;
}
