import LegalDocument from "@/components/legal-document";
export const dynamic = "force-dynamic";
export const metadata = { title: "Sīkdatnes" };
export default function Page() {
  return <LegalDocument documentKey="cookies" />;
}
