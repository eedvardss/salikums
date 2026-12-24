import type { IndustryComparison } from "@shared/lib/industry-comparison";
import { date, number } from "@shared/lib/format";
import { PeerNotes } from "../peer-benchmarks";
import { AboutData } from "@design/company-tab-ui";

const missingRankReasons = {
  inactive: "tas nav aktīvs.",
  missing_report: "nav salīdzināma izvēlētā gada pārskata.",
  missing_size_reference: "apgrozījuma filtram nav pozitīva apgrozījuma.",
};

/** "Par datiem": who is compared, how ranks and benchmarks are computed, and from what. */
export function ComparisonMethod({
  result,
  year,
  scope,
}: {
  result: IndustryComparison;
  year: number | undefined;
  scope: string;
}) {
  return (
    <AboutData>
      <p>
        {year}. gada individuālie pārskati; darbinieki no gada pārskata (UR).
      </p>
      <p>
        Aktīvi uzņēmumi{" "}
        {scope === "class"
          ? "ar tādu pašu NACE kodu"
          : "tajā pašā NACE divīzijā"}{" "}
        ({result.industry}), kuriem ir izvēlētā gada individuālais EUR pārskats
        par pilnu kalendāro gadu. Vietas aprēķina visā atlasē (
        {number(result.ranked_total)} uzņēmumi), ieskaitot šo uzņēmumu, ja tas
        atbilst atlasei. Kolonnas kārto visu atlasi, ne tikai redzamās rindas.
        Vienādu vērtību gadījumā kārto pēc reģistrācijas numura; trūkstošas
        vērtības ir saraksta beigās. Ja starp redzamajām rindām ir izlaistas
        vietas, tās ielādējas automātiski, ritinot sarakstu.
      </p>
      {result.company_rank_reason && (
        <p>
          Šim uzņēmumam nav vietas atlasē:{" "}
          {missingRankReasons[result.company_rank_reason]}
        </p>
      )}
      <p>
        “Līdzīgs apgrozījums” atlasa uzņēmumus ar 50–200% no šī uzņēmuma
        apgrozījuma. Vienāds NACE kods neapstiprina tiešu konkurenci; saistīti
        uzņēmumi netiek izslēgti.
      </p>
      {result.benchmarks && <PeerNotes data={result.benchmarks} />}
      <p>
        Katram rādītājam atsevišķi norādīts uzņēmumu skaits ar zināmu vērtību;
        trūkstošus rādītājus neuzskata par nulli. Mediāna ir vidējā sakārtotā
        vērtība, bet “vidējie 50%” ir 25.–75. procentiles diapazons, aprēķināts
        ar lineāru interpolāciju pozīcijā (n−1) × p. Šī uzņēmuma procentile P =
        100 × (zemākas vērtības + puse vienādo vērtību) / uzņēmumu skaits ar
        zināmu vērtību. Tā raksturo rādītāja vietu atlasē, nevis uzņēmuma
        kvalitāti; mazās izlasēs etalons ir mazāk raksturojošs. Vidējo 50%
        diapazonu rāda tikai tad, ja rādītājs zināms vismaz četriem citiem
        uzņēmumiem.
      </p>
      <p>
        Peļņas marža = peļņa pēc nodokļa / pozitīvs apgrozījums. Darbinieki ir
        no tā paša gada pārskata, nevis jaunākā VID ceturkšņa. Nozares kods nāk
        no jaunākajiem pieejamajiem VID datiem un var neatspoguļot vēsturisko
        gadu. Avoti: UR gada pārskati un VID. Datu kopija:{" "}
        {date(result.snapshot_at)}
      </p>
    </AboutData>
  );
}
