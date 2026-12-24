import LegalDocument from "@/components/legal-document";
import CorrectionRequest from "@/components/correction-request";
import { getLegalOperator } from "@shared/lib/legal-content";
import { companyParam } from "@shared/routes/route-params";

export const dynamic = "force-dynamic";
export { correctionsMetadata as metadata } from "@shared/routes/page-metadata";
export default async function Page({
  searchParams,
}: {
  searchParams: Promise<{ company?: string | string[] }>;
}) {
  const reference = companyParam((await searchParams).company);
  const operator = getLegalOperator();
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
