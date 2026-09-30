import { Suspense } from "react";
import FundingSearch from "@/components/funding-search";
export const metadata = {
  title: "Finansējums",
  robots: { index: false, follow: true },
};
export default function Page() {
  return (
    <Suspense
      fallback={
        <main id="main" className="browse-page">
          <h1>Finansējums</h1>
          <p role="status">Ielādē projektus…</p>
        </main>
      }
    >
      <FundingSearch />
    </Suspense>
  );
}
