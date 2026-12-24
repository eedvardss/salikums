import { number, plural } from "@shared/lib/format";
import { RecordRow } from "../workbench/record-list";
import { professionalKinds } from "@shared/lib/professional";
import { companyNames, professionalMatchText } from "@shared/lib/person";
import {
  matchedKinds,
  personHref,
  professionalNumber,
  roleNames,
} from "@shared/components/people-search/person-hit";
import type { PersonSearchHit } from "@shared/components/people-search/use-person-search";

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
        {professionalKinds[person.kind]} · {professionalNumber(person)}
      </RecordRow>
    );
  return (
    <RecordRow
      {...row}
      aside={`${number(person.company_count)} ${plural(person.company_count, "uzņēmums", "uzņēmumi")}`}
    >
      <p>
        {roleNames(person)}
        {": "}
        {companyNames(person.companies, person.company_count)}
      </p>
      {person.professional_match_count > 0 && (
        <p title={professionalMatchText}>
          Saistīts ieraksts: {matchedKinds(person)}
        </p>
      )}
    </RecordRow>
  );
}
