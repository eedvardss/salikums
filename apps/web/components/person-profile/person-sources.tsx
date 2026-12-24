import { ArrowUpRight, Info } from "lucide-react";
import type { PersonOverview } from "@shared/lib/types";
import { date } from "@shared/lib/format";

const sourceTitles: Record<string, string> = {
  officers: "Amatpersonas",
  members: "Dalībnieki",
  stockholders: "Akcionāri",
  beneficial_owners: "Patiesie labuma guvēji",
};

/** Where the roles come from, and how far linking them to one person can be trusted. */
export function PersonSources({ data }: { data: PersonOverview }) {
  return (
    <details className="statement-info person-source-info">
      <summary>
        <Info size={13} />
        Datu avoti un aktualitāte
      </summary>
      <p>
        Avota kopija: {date(data.snapshot_at)}. Šeit apkopotas publicētās
        amatpersonu, dalībnieku, akcionāru un patieso labuma guvēju lomas.
      </p>
      <p>
        Lomu sasaistīšanai nepieciešams sakrītošs vārds un uzvārds un avotā
        publicētā personas koda daļa. Daļēji identifikācijas dati nav unikāli,
        tāpēc sasaistīšana nav oficiāls identitātes apstiprinājums. Pretrunīgi
        dati un tikai vārda sakritības netiek automātiski apvienotas. Vārdu
        secību koriģē tikai pēc avotā atsevišķi norādīta vārda un uzvārda.
      </p>
      <p>
        Uzņēmuma statuss nenorāda uz konkrētās lomas spēkā esamību. Datu kopija
        var neietvert iepriekšējās lomas un uzņēmumus; šis nav pilns personas
        vēstures reģistrs.
      </p>
      <ul>
        {data.sources.map((source) => (
          <li key={source.name}>
            <a href={source.url} target="_blank" rel="noreferrer">
              {sourceTitles[source.name]}
              <ArrowUpRight size={12} />
            </a>
            <span>{date(source.observed_at)}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}
