import type { SearchHit } from "@shared/components/use-universal-search";
import CompanyPreview from "./company-preview";
import { PersonPreview, ProfessionalPreview } from "./person-preview";
import Preview from "./preview";
import ProjectPreview from "./project-preview";

/** The marked search result, whatever kind it is. */
export default function HitPreview({ hit }: { hit: SearchHit }) {
  if (hit.kind === "companies") return <CompanyPreview id={hit.id} />;
  if (hit.kind === "projects") return <ProjectPreview id={hit.id} />;
  if (hit.kind === "people") {
    // "person:…" or "professional:…", then the record's own reference.
    const [source, ...reference] = hit.id.split(":");
    const Person = source === "person" ? PersonPreview : ProfessionalPreview;
    return <Person reference={reference.join(":")} href={hit.href} />;
  }
  return (
    <Preview
      title={hit.title}
      note={<p>{hit.description}</p>}
      open={{ href: hit.href, label: "Atvērt" }}
    />
  );
}
