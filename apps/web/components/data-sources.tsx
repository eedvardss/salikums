import type { ReactNode } from "react";
import { ArrowUpRight, Info } from "lucide-react";
import type { Profile } from "@shared/lib/types";
import { date } from "@shared/lib/format";
import {
  copyDateNote,
  copyDates,
  readingNotes,
} from "@shared/lib/source-notes";
import { groupedSources, safeUrl } from "@shared/lib/supplemental";

function External({ href, children }: { href: unknown; children: ReactNode }) {
  const url = safeUrl(href);
  return url ? (
    <a className="source-link" href={url} target="_blank" rel="noreferrer">
      {children}
      <ArrowUpRight size={13} />
    </a>
  ) : (
    <>{children}</>
  );
}

/** The registers behind the profile with their dates, and how to read the figures. */
export default function DataSources({
  sources,
  snapshot,
}: {
  sources: Profile["sources"];
  snapshot: string;
}) {
  const rows = groupedSources(sources);
  return (
    <div className="provenance">
      <div className="snapshot-line">
        <span>Datu kopija</span>
        <strong>{date(snapshot)}</strong>
      </div>
      <p className="source-intro">{copyDateNote}</p>
      <ul className="sources-list compact-sources">
        {rows.map((s) => (
          <li key={`${s.name}:${s.url}`}>
            <External href={s.url}>{s.name}</External>
            <span>{copyDates(s)}</span>
          </li>
        ))}
      </ul>
      <details className="statement-info">
        <summary>
          <Info size={13} /> Par datu interpretāciju
        </summary>
        {readingNotes.map((note) => (
          <p key={note}>{note}</p>
        ))}
      </details>
    </div>
  );
}
