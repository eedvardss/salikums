import { useState } from "react";
import Link from "next/link";
import type { Profile } from "@shared/lib/types";
import { DataSources } from "@/components/supplemental-sections";

/** "Datu avoti un aktualitāte": a collapsed source list and the correction link. */
export function ProfileSources({
  sources,
  snapshot,
  company,
}: {
  sources: Profile["sources"];
  snapshot: Profile["coverage"]["snapshot_at"];
  company: string;
}) {
  const [open, setOpen] = useState(false);
  return (
    <section className="centrs-sources">
      <button
        className="text-action source-toggle"
        aria-expanded={open}
        aria-controls="sources-panel"
        onClick={() => setOpen(!open)}
      >
        Datu avoti un aktualitāte
      </button>
      <div id="sources-panel" hidden={!open}>
        <DataSources sources={sources} snapshot={snapshot} />
        <Link
          className="text-action"
          href={`/data-corrections?company=${company}`}
        >
          Ziņot par kļūdu šajā profilā
        </Link>
      </div>
    </section>
  );
}
