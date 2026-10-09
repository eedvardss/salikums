import { Suspense } from "react";
import { BrowseLoading } from "@/components/browse-header";
import CompanyRankings from "@/components/company-rankings";

export const metadata = {
  title: "TOP uzņēmumi",
  description:
    "Lielākie uzņēmumi pēc apgrozījuma, peļņas, darbinieku skaita, aktīviem vai pašu kapitāla — nozarē un pašvaldībā, ar dalītām vietām un datu pārklājumu.",
  robots: { index: false, follow: true },
};

export default function Page() {
  return (
    <Suspense
      fallback={
        <BrowseLoading title="TOP uzņēmumi" message="Ielādē sarakstu…" />
      }
    >
      <CompanyRankings />
    </Suspense>
  );
}
