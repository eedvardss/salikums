import LegalDocument from "@/components/legal-document";
import { RecentCompaniesSettings } from "@shared/components/recent-companies";
export const dynamic = "force-dynamic";
export const metadata = { title: "Sīkdatnes" };
export default function Page() {
  return (
    <LegalDocument
      documentKey="cookies"
      sectionControls={{
        "recent-companies": <RecentCompaniesSettings />,
      }}
    />
  );
}
