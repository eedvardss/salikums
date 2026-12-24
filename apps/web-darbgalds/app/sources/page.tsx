import Link from "next/link";
import SourceDates from "@/components/source-dates";
import TextPage from "@/components/text-page";
import SideSection from "@/components/workbench/side-section";
import { sourceNotes } from "@shared/components/sources/source-notes";
import { loadSources } from "@shared/routes/page-data";

export const dynamic = "force-dynamic";
export { sourcesMetadata as metadata } from "@shared/routes/page-metadata";

export default async function SourcesPage() {
  const data = await loadSources();
  return (
    <TextPage
      current="sources"
      title="Datu avoti un aktualitāte"
      lead="Katram avotam savs tvērums, datums un izmantošanas nosacījumi."
      sections={sourceNotes}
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
