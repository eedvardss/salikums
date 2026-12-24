import LegalDocument from "@/components/legal-document";
import CorrectionRequest from "@/components/correction-request";
import { getLegalOperator } from "@shared/lib/legal-content";
export const dynamic = "force-dynamic";
export const metadata = { title: "Datu labošana" };
export default async function Page({
  searchParams,
}: {
  searchParams: Promise<{ company?: string }>;
}) {
  const { company } = await searchParams;
  const operator = getLegalOperator();
  const reference = company && /^[0-9]{11}$/.test(company) ? company : "";
  return (
    <LegalDocument documentKey="corrections">
      <CorrectionRequest
        key={reference}
        company={reference}
        email={operator.privacyEmail || undefined}
      />
    </LegalDocument>
  );
}
