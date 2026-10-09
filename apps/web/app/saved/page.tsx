import { Suspense } from "react";
import { BrowseLoading } from "@/components/browse-header";
import SavedLists from "@/components/saved-lists";

export const metadata = {
  title: "Saglabātie uzņēmumi",
  description:
    "Tavi uzņēmumu saraksti un piezīmes, kas glabājas tikai šajā pārlūkā, ar pašreizējiem reģistra un gada pārskatu datiem.",
  robots: { index: false, follow: true },
};

export default function Page() {
  return (
    <Suspense
      fallback={
        <BrowseLoading
          title="Saglabātie uzņēmumi"
          message="Ielādē saglabātos sarakstus…"
        />
      }
    >
      <SavedLists />
    </Suspense>
  );
}
