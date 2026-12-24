import Link from "next/link";
import SourceDates from "@/components/source-dates";
import { companyNotes } from "@/components/sources/company-notes";
import { licenceNotes } from "@/components/sources/licence-notes";
import { mapNotes } from "@/components/sources/map-notes";
import { publicMoneyNotes } from "@/components/sources/public-money-notes";
import TextPage from "@/components/text-page";
import SideSection from "@/components/workbench/side-section";
import { fetchApi } from "@shared/lib/api";
import type { Profile } from "@shared/lib/types";

export const dynamic = "force-dynamic";
export const metadata = { title: "Datu avoti un aktualitāte" };

type Sources = { sources: Profile["sources"]; snapshot_at: string };

export default async function SourcesPage() {
  const response = await fetchApi("sources").catch(() => null);
  const data = response?.ok ? ((await response.json()) as Sources) : null;
  return (
    <TextPage
      current="sources"
      title="Datu avoti un aktualitāte"
      lead="Katram avotam savs tvērums, datums un izmantošanas nosacījumi."
      sections={[
        ...companyNotes,
        ...publicMoneyNotes,
        ...mapNotes,
        ...licenceNotes,
      ]}
      sideLabel="Kopijas datumi"
      side={
        <SideSection title="Avotu saraksts un kopijas datums">
          {data ? (
            <SourceDates sources={data.sources} snapshot={data.snapshot_at} />
          ) : (
            <p role="status">Avotu saraksts īslaicīgi nav pieejams.</p>
          )}
          <p>
            <Link href="/data-corrections">Ziņot par kļūdu</Link>
          </p>
        </SideSection>
      }
    />
  );
}
