import { ArrowUpRight, Info } from "lucide-react";
import {
  professionalScopeText,
  professionalSources,
  registerPage,
  sourceCopyText,
} from "@shared/lib/professional";

/** The registers behind the shown records and the dates of their copies. */
export function ProfessionalSources(
  records: Parameters<typeof professionalSources>[0],
) {
  return (
    <details className="statement-info person-source-info">
      <summary>
        <Info size={13} />
        Datu avoti un aktualitāte
      </summary>
      {professionalSources(records).map(({ source, label }) => (
        <p key={source.source_url}>
          <a href={registerPage(source)} target="_blank" rel="noreferrer">
            {label}
            <ArrowUpRight size={12} />
          </a>
          {" · "}
          {sourceCopyText(source)}
        </p>
      ))}
      <p>{professionalScopeText}</p>
    </details>
  );
}
