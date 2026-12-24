import LegalDocument from "@/components/legal-document";
export const dynamic = "force-dynamic";
export { termsMetadata as metadata } from "@shared/routes/page-metadata";
export default function Page() {
  return <LegalDocument documentKey="terms" />;
}
