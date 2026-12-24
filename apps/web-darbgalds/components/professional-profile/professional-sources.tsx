import SideSection from "../workbench/side-section";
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
    <SideSection title="Datu avoti un aktualitāte">
      <ul>
        {professionalSources(records).map(({ source, label }) => (
          <li key={source.source_url}>
            <a href={registerPage(source)} target="_blank" rel="noreferrer">
              {label}
            </a>
            <small>{sourceCopyText(source)}</small>
          </li>
        ))}
      </ul>
      <p>{professionalScopeText}</p>
    </SideSection>
  );
}
