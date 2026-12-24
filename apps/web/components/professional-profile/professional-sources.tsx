import { ArrowUpRight, Info } from "lucide-react";
import { date } from "@shared/lib/format";
import type {
  ProfessionalOverview,
  ProfessionalSource,
} from "@shared/lib/professional";

/** A record's dataset page on the open-data portal, without the single file. */
export const registerPage = (record: ProfessionalSource) =>
  record.source_url.split("/resource/")[0];

/** Each source file once, labelled by the first section that uses it. */
function labelledSources(sections: [string, readonly ProfessionalSource[]][]) {
  const sources = new Map<
    string,
    { source: ProfessionalSource; label: string }
  >();
  for (const [label, records] of sections)
    for (const source of records)
      if (!sources.has(source.source_url))
        sources.set(source.source_url, { source, label });
  return [...sources.values()];
}

/** The registers behind the shown records and the dates of their copies. */
export function ProfessionalSources({
  profile,
  credentials,
  affiliations,
  history,
}: {
  profile: ProfessionalOverview["profile"];
  credentials: readonly ProfessionalSource[];
  affiliations: readonly ProfessionalSource[];
  history: readonly ProfessionalSource[];
}) {
  const sources = labelledSources([
    ["Reģistrs un kvalifikācija", [profile, ...credentials]],
    ["Profesionālā darbība", affiliations],
    ["Statusa vēsture", history],
  ]);
  return (
    <details className="statement-info person-source-info">
      <summary>
        <Info size={13} />
        Datu avoti un aktualitāte
      </summary>
      {sources.map(({ source, label }) => (
        <p key={source.source_url}>
          <a href={registerPage(source)} target="_blank" rel="noreferrer">
            {label}
            <ArrowUpRight size={12} />
          </a>
          {" · "}
          Kopija iegūta {date(source.acquired_at)}
          {source.source_updated_at
            ? ` · atjaunota ${date(source.source_updated_at)}`
            : ""}
        </p>
      ))}
      <p>
        Pārskats attiecas uz šo profesionālā reģistra ierakstu. Vienāda vārda
        personas un dažādi sertifikāti netiek automātiski apvienoti.
      </p>
    </details>
  );
}
