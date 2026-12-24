import { number, plural } from "@shared/lib/format";
import {
  professionalIdLabel,
  professionalKinds,
} from "@shared/lib/professional";
import { RecordRow } from "../workbench/record-list";
import type {
  DirectoryPerson,
  PersonSearchHit,
} from "@shared/components/people-search/use-person-search";

const roleLabels = {
  officers: "Amatpersona",
  members: "Dalībnieks",
  stockholders: "Akcionārs",
  beneficial_owners: "Patiesais labuma guvējs",
};

/** The person's page; the query lets it lead back to this search. */
export const personHref = (person: PersonSearchHit, query: string) =>
  `/${"kind" in person ? "professional" : "person"}/${encodeURIComponent(person.reference)}?q=${encodeURIComponent(query)}`;

/** One found person: name, roles and companies, or licence kind and number. */
export default function PersonRow({
  person,
  query,
  rowProps,
}: {
  person: PersonSearchHit;
  query: string;
  rowProps: object;
}) {
  const row = { title: person.name, href: personHref(person, query), rowProps };
  if ("kind" in person)
    return (
      <RecordRow {...row} aside={person.status}>
        {professionalKinds[person.kind]} ·{" "}
        {`${professionalIdLabel(person.kind)} ${person.source_id}`}
      </RecordRow>
    );
  return (
    <RecordRow
      {...row}
      aside={`${number(person.company_count)} ${plural(person.company_count, "uzņēmums", "uzņēmumi")}`}
    >
      <p>
        {person.role_kinds.map((kind) => roleLabels[kind]).join(" · ")}
        {": "}
        {person.companies.map((company) => company.name).join(" · ")}
        {hiddenCompaniesText(person)}
      </p>
      {person.professional_match_count > 0 && (
        <p title="Sakritība pēc vārda un uzņēmuma; personas identitāte nav apstiprināta.">
          Saistīts ieraksts:{" "}
          {person.professional_match_kinds
            .map((kind) => professionalKinds[kind])
            .join(" · ")}
        </p>
      )}
    </RecordRow>
  );
}

/** " · +4" when the person has more companies than the row lists. */
function hiddenCompaniesText(person: DirectoryPerson) {
  const hidden = person.company_count - person.companies.length;
  return hidden > 0 ? ` · +${hidden}` : "";
}
