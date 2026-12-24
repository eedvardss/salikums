import { Suspense } from "react";
import CompanyRankings from "@/components/rankings/company-rankings";
import LoadingFrame from "@/components/workbench/loading-frame";
import { CompanySections } from "@/components/workbench/section-links";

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
        <LoadingFrame
          title="TOP uzņēmumi"
          message="Ielādē sarakstu…"
          rail={<CompanySections current="top" />}
        />
      }
    >
      <CompanyRankings />
    </Suspense>
  );
}
