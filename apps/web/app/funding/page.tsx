import { Suspense } from "react";
import FundingSearch from "@/components/funding-search";
export const metadata = {
  title: "Publiskā nauda · ES projekti",
  robots: { index: false, follow: true },
};
export default function Page() {
  return (
    <Suspense
      fallback={
        <main id="main" className="browse-page">
          <h1>Publiskā nauda</h1>
          <p role="status">Ielādē projektus…</p>
        </main>
      }
    >
      <FundingSearch />
    </Suspense>
  );
}
