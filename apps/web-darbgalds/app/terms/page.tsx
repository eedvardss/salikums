import LegalDocument from "@/components/legal-document";
export const dynamic = "force-dynamic";
export const metadata = { title: "Lietošanas noteikumi" };
export default function Page() {
  return <LegalDocument documentKey="terms" />;
}
