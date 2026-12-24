import type { Profile } from "@shared/lib/types";
import { money, number, plural } from "@shared/lib/format";
import {
  factCount,
  factLine,
  factSourceCaption,
  familyTitles,
  type FactFamily,
  type RegisterHighlight,
} from "@shared/lib/register-facts";

/** Entries of official registers per kind, with the VID rating and latest taxes. */
export function RegisterSection({
  data,
  flags,
}: {
  data: Profile;
  flags: RegisterHighlight[];
}) {
  const { register_facts: facts, rating } = data;
  const latestTaxes = data.taxes[0];
  const counts = (facts?.counts || {}) as Partial<Record<FactFamily, number>>;
  return (
    <section>
      <h2>Oficiālie reģistru ieraksti</h2>
      {facts?.available && factCount(facts) > 0 ? (
        <>
          <ul className="pr-list">
            {(Object.keys(counts) as FactFamily[])
              .filter((family) => counts[family])
              .map((family) => (
                <li key={family}>
                  {familyTitles[family]}: {number(counts[family])}{" "}
                  {plural(counts[family] || 0, "ieraksts", "ieraksti")}
                  {flags
                    .filter((flag) => flag.family === family)
                    .flatMap((flag) => flag.items)
                    .slice(0, 3)
                    .map((item) => (
                      <span className="pr-note" key={item.id}>
                        {factLine(item)}
                      </span>
                    ))}
                </li>
              ))}
          </ul>
          <p className="pr-note">
            Avoti:{" "}
            {facts.sources
              .map(
                (s) =>
                  `${s.title} (${s.publisher}, ${s.licence_id}; ${factSourceCaption(s)})`,
              )
              .join("; ")}
            .
          </p>
        </>
      ) : (
        <p className="pr-note">
          Šajā datu kopijā ieraksti nav atrasti. Ierakstu neesamība nav
          apliecinājums risku neesamībai.
        </p>
      )}
      {rating && (
        <p className="pr-note">
          VID reitings {rating.value}: {rating.description} · {rating.date}
        </p>
      )}
      {latestTaxes && (
        <p className="pr-note">
          VID nodokļi {latestTaxes.year}. gadā: samaksāti{" "}
          {money(latestTaxes.total_paid)}; vidēji nodarbināti{" "}
          {number(latestTaxes.employees)}.
        </p>
      )}
    </section>
  );
}
