import { number } from "@shared/lib/format";
import {
  checkedLists,
  confirmed,
  hiddenNote,
  listCounts,
  matchLabel,
  type CompanySanctions,
  type SanctionsMatch,
} from "@shared/lib/sanctions";
import type { LoadedSanctions } from "./use-printing";

const MAX_MATCHES = 8;

export function SanctionsSection({ loaded }: { loaded: LoadedSanctions }) {
  return (
    <section>
      <h2>Sankciju saraksti</h2>
      {loaded === undefined && (
        <p className="pr-note">Pārbaude tiek ielādēta…</p>
      )}
      {loaded === null && (
        <p className="pr-note">
          Sankciju sarakstu pārbaudi neizdevās ielādēt; tā nav iekļauta
          atskaitē.
        </p>
      )}
      {loaded && !loaded.available && (
        <p className="pr-note">Sankciju saraksti vēl nav importēti.</p>
      )}
      {loaded?.available && <ScreeningResult screening={loaded} />}
    </section>
  );
}

function ScreeningResult({ screening }: { screening: CompanySanctions }) {
  const { matches } = screening;
  const shown = matches.slice(0, MAX_MATCHES);
  const hidden = hiddenNote(screening.counts.hidden);
  return (
    <>
      <p>
        Uzņēmums, iepriekšējie nosaukumi, amatpersonas, dalībnieki, akcionāri un
        patiesie labuma guvēji pārbaudīti pret:{" "}
        {checkedLists(screening.checked).replace(/\.$/, "")}. Rezultāts:{" "}
        {listCounts(screening.counts)}.
      </p>
      {shown.length > 0 && (
        <ul className="pr-list">
          {shown.map((match) => (
            <MatchItem
              key={`${match.entry.id}:${match.subject.role}:${match.subject.name}`}
              match={match}
              screening={screening}
            />
          ))}
        </ul>
      )}
      {matches.length > shown.length && (
        <p className="pr-note">
          Un vēl {number(matches.length - shown.length)} sakritības tiešsaistes
          profilā.
        </p>
      )}
      {hidden && <p className="pr-note">{hidden}</p>}
      <p className="pr-note">
        Iespējama vārda sakritība nav apstiprinājums, ka tā ir viena un tā pati
        persona vai uzņēmums.
      </p>
    </>
  );
}

function MatchItem({
  match,
  screening,
}: {
  match: SanctionsMatch;
  screening: CompanySanctions;
}) {
  const { entry, subject } = match;
  const list = screening.checked.find((source) => source.key === entry.source);
  return (
    <li>
      {entry.name} · {matchLabel(match)}
      <span className="pr-note">
        {confirmed(match) ? "" : `${subject.role_label}: ${subject.name} · `}
        {list?.short_title || entry.source}
        {entry.regimes.length ? ` · ${entry.regimes.join(", ")}` : ""}
      </span>
    </li>
  );
}
