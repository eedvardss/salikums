import LegalDocument from "@/components/legal-document";
export const dynamic = "force-dynamic";
export { privacyMetadata as metadata } from "@shared/routes/page-metadata";
export default function Page() {
  return <LegalDocument documentKey="privacy" />;
}
