import LegalDocument from "@/components/legal-document";
import { RecentCompaniesSettings } from "@/components/recent-companies";
import { SavedListsSettings } from "@/components/saved-lists-settings";
export const dynamic = "force-dynamic";
export const metadata = { title: "Sīkdatnes" };
export default function Page() {
  return (
    <LegalDocument
      documentKey="cookies"
      sectionControls={{
        "recent-companies": <RecentCompaniesSettings />,
        "saved-lists": <SavedListsSettings />,
      }}
    />
  );
}
