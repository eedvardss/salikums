import type { PersonGroup, Profile } from "@shared/lib/types";
import { number } from "@shared/lib/format";
import { roleDate, roleDetails, roleLabel } from "../people";

const MAX_PEOPLE = 40;

/** A role with its details and date in brackets, as far as they are published. */
function roleText(role: PersonGroup["roles"][number]) {
  const known = [roleDetails(role), roleDate(role)].filter(Boolean);
  return `${roleLabel(role)}${known.length ? ` (${known.join(" · ")})` : ""}`;
}

export function PeopleSection({ people }: { people: Profile["people"] }) {
  return (
    <section>
      <h2>Cilvēki un īpašnieki</h2>
      {people.groups.length ? (
        <>
          <ul className="pr-people">
            {people.groups.slice(0, MAX_PEOPLE).map((person) => (
              <li key={person.id}>
                <strong>{person.name}</strong>
                {person.roles.map((role, index) => (
                  <span key={`${role.source_kind}:${role.id}:${index}`}>
                    {roleText(role)}
                  </span>
                ))}
              </li>
            ))}
          </ul>
          {people.groups.length > MAX_PEOPLE && (
            <p className="pr-note">
              Un vēl {number(people.groups.length - MAX_PEOPLE)} ieraksti
              tiešsaistes profilā.
            </p>
          )}
        </>
      ) : (
        <p className="pr-note">Šajā datu kopijā nav ierakstu.</p>
      )}
    </section>
  );
}
