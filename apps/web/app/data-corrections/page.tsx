import LegalDocument from "@/components/legal-document";
export const dynamic = "force-dynamic";
export const metadata = { title: "Datu labošana" };
export default function Page() {
  return <LegalDocument documentKey="corrections" />;
}
