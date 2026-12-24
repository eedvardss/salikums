import type { PersonOverview } from "@shared/lib/types";
import { date } from "@shared/lib/format";
import SideSection from "../workbench/side-section";

const sourceTitles: Record<string, string> = {
  officers: "Amatpersonas",
  members: "Dalībnieki",
  stockholders: "Akcionāri",
  beneficial_owners: "Patiesie labuma guvēji",
  register_name_history: "Uzņēmumu nosaukumu vēsture",
  equity_capitals: "Pamatkapitāls",
};

/** Where the roles come from, and how far linking them to one person can be trusted. */
export function PersonSources({ data }: { data: PersonOverview }) {
  return (
    <>
      <SideSection title="Kā sasaistītas lomas">
        <p>
          {data.match_method === "name_mask"
            ? "Lomas sasaistītas pēc vārda un papildu avota datiem."
            : "Šim ierakstam nepietiek datu citu lomu drošai sasaistīšanai."}
        </p>
        <p>
          Lomu sasaistīšanai nepieciešams sakrītošs vārds un uzvārds un avotā
          publicētā personas koda daļa. Daļēji identifikācijas dati nav unikāli,
          tāpēc sasaistīšana nav oficiāls identitātes apstiprinājums. Pretrunīgi
          dati un tikai vārda sakritības netiek automātiski apvienotas. Vārdu
          secību koriģē tikai pēc avotā atsevišķi norādīta vārda un uzvārda.
        </p>
      </SideSection>
      <SideSection title="Datu avoti un aktualitāte">
        <p>
          Avota kopija: {date(data.snapshot_at)} Šeit apkopotas publicētās
          amatpersonu, dalībnieku, akcionāru un patieso labuma guvēju lomas.
        </p>
        <p>
          Uzņēmuma statuss nenorāda uz konkrētās lomas spēkā esamību. Datu
          kopija var neietvert iepriekšējās lomas un uzņēmumus; šis nav pilns
          personas vēstures reģistrs.
        </p>
        <ul>
          {data.sources.map((source) => (
            <li key={source.name}>
              <a href={source.url} target="_blank" rel="noreferrer">
                {sourceTitles[source.name] ?? source.name}
              </a>
              <small>{date(source.observed_at)}</small>
            </li>
          ))}
        </ul>
      </SideSection>
    </>
  );
}
