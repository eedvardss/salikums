import { Fragment } from "react";
import Link from "next/link";
import { DataSources } from "@/components/supplemental-sections";
import { sourceNotes } from "@shared/components/sources/source-notes";
import { loadSources } from "@shared/routes/page-data";
export const dynamic = "force-dynamic";
export { sourcesMetadata as metadata } from "@shared/routes/page-metadata";
export default async function SourcesPage() {
  const data = await loadSources();
  return (
    <main id="main" className="legal-page">
      <header>
        <h1>Datu avoti un aktualitāte</h1>
        <p>Katram avotam savs tvērums, datums un izmantošanas nosacījumi.</p>
      </header>
      <div className="legal-body sources-body">
        {sourceNotes.map(({ id, title, body }) => (
          <Fragment key={id}>
            <h2>{title}</h2>
            {body}
          </Fragment>
        ))}
        <h2>Avotu saraksts un kopijas datums</h2>
        {data ? (
          <DataSources sources={data.sources} snapshot={data.snapshot_at} />
        ) : (
          <p role="status">Avotu saraksts īslaicīgi nav pieejams.</p>
        )}
        <nav className="legal-nav">
          <Link href="/data-corrections">Ziņot par kļūdu</Link>
          <Link href="/privacy">Privātuma politika</Link>
        </nav>
      </div>
    </main>
  );
}
