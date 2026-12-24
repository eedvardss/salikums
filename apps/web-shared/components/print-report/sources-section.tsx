import type { Profile } from "@shared/lib/types";
import { date } from "@shared/lib/format";
import { groupedSources } from "@shared/lib/supplemental";

/** Source names listed together when they share a site and copy dates. */
function namesByOrigin(sources: Profile["sources"]) {
  const groups = new Map<string, string[]>();
  for (const source of groupedSources(sources)) {
    const first = date(source.first);
    const last = date(source.last);
    const dates = first === last ? first : `${first}–${last}`;
    const origin = `${new URL(source.url).hostname} · ${dates}`;
    groups.set(origin, [...(groups.get(origin) || []), source.name]);
  }
  return [...groups];
}

export function SourcesSection({ data }: { data: Profile }) {
  const { coverage, sources } = data;
  return (
    <section className="pr-sources">
      <h2>Datu avoti un robežas</h2>
      <p>
        Datu kopija: {date(coverage.snapshot_at)} Kopijas datums nenorāda, kad
        mainījies katrs ieraksts; aktuālo informāciju pārbaudi pirmavotā.
      </p>
      <ul className="pr-list pr-compact">
        {namesByOrigin(sources).map(([origin, names]) => (
          <li key={origin}>
            {names.join(", ")}
            <span className="pr-note">{origin}</span>
          </li>
        ))}
      </ul>
      <ul className="pr-list pr-compact">
        {coverage.notes.map((note) => (
          <li key={note}>{note}</li>
        ))}
      </ul>
    </section>
  );
}
