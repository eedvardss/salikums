import { ArrowUpRight, Info } from "lucide-react";
import type { PersonOverview } from "@shared/lib/types";
import { date } from "@shared/lib/format";
import { personSourceTitle } from "@shared/lib/person";
import {
  publishedRolesText,
  RoleLimitsText,
  RoleLinkingText,
} from "@shared/components/person-profile/person-sources-text";

/** Where the roles come from, and how far linking them to one person can be trusted. */
export function PersonSources({ data }: { data: PersonOverview }) {
  return (
    <details className="statement-info person-source-info">
      <summary>
        <Info size={13} />
        Datu avoti un aktualitāte
      </summary>
      <p>
        Avota kopija: {date(data.snapshot_at)} {publishedRolesText}
      </p>
      <RoleLinkingText />
      <RoleLimitsText />
      <ul>
        {data.sources.map((source) => (
          <li key={source.name}>
            <a href={source.url} target="_blank" rel="noreferrer">
              {personSourceTitle(source.name)}
              <ArrowUpRight size={12} />
            </a>
            <span>{date(source.observed_at)}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}
