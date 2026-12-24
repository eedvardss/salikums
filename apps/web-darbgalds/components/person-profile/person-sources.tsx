import type { PersonOverview } from "@shared/lib/types";
import { date } from "@shared/lib/format";
import { personSourceTitle, roleMatchText } from "@shared/lib/person";
import {
  publishedRolesText,
  RoleLimitsText,
  RoleLinkingText,
} from "@shared/components/person-profile/person-sources-text";
import SideSection from "../workbench/side-section";

/** Where the roles come from, and how far linking them to one person can be trusted. */
export function PersonSources({ data }: { data: PersonOverview }) {
  return (
    <>
      <SideSection title="Kā sasaistītas lomas">
        <p>{roleMatchText(data.match_method)}</p>
        <RoleLinkingText />
      </SideSection>
      <SideSection title="Datu avoti un aktualitāte">
        <p>
          Avota kopija: {date(data.snapshot_at)} {publishedRolesText}
        </p>
        <RoleLimitsText />
        <ul>
          {data.sources.map((source) => (
            <li key={source.name}>
              <a href={source.url} target="_blank" rel="noreferrer">
                {personSourceTitle(source.name)}
              </a>
              <small>{date(source.observed_at)}</small>
            </li>
          ))}
        </ul>
      </SideSection>
    </>
  );
}
