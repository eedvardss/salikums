import { DEFAULT_EXPORT_LIMIT } from "../../lib/discovery-export";
import { number } from "../../lib/format";
import type { DiscoveryOptions } from "./use-discovery-options";

/** What the company list's figures, codes and CSV contain. */
export default function DiscoveryDataText({
  options,
}: {
  options: DiscoveryOptions | null;
}) {
  return (
    <>
      <p>
        Finanšu atlase izmanto izvēlētā kalendārā gada individuālos pārskatus
        EUR. Trūkstoši rādītāji netiek aizstāti ar nulli. Atrašanās vieta meklē
        juridiskajā adresē un VID norādītajā teritorijā.
      </p>
      <p>
        Vidējā mēneša bruto alga ir aplēse pēc katra uzņēmuma jaunākā VID
        perioda, kas norādīts pie summas. Tā nav izvēlētā gada pārskata alga.
        Samaksātās VSAOI dala ar vispārējo iemaksu likmi, tā paša perioda VID
        vidējo darbinieku skaitu un mēnešu skaitu. Izmaiņas rāda pret tieši
        iepriekšējo ceturksni vai gadu. Maksājumu nobīdes, īpašas likmes un
        nodarbinātības izmaiņas var ietekmēt aplēsi. Tā nav neto alga vai pilnas
        slodzes algas rādītājs. Aplēsi nerādām, ja darbinieku ir mazāk par trim
        vai dati nav pietiekami. Avots:{" "}
        <a
          href="https://data.gov.lv/dati/dataset/nodoklu-maksataju-taksacijas-ceturksni-samaksato-vid-administreto-nodoklu-kopsummas"
          target="_blank"
          rel="noreferrer"
        >
          VID publiskotie nodokļu maksājumi
        </a>
        .
      </p>
      <p>
        NACE kods saglabāts no jaunākā pieejamā VID gada ieraksta; klasifikatora
        versija avotā nav norādīta. Nosaukumi atlasē ir no{" "}
        <a
          href={
            options?.industry_source_url ||
            "https://data.gov.lv/dati/dataset/nace21"
          }
          target="_blank"
          rel="noreferrer"
        >
          CSP {options?.industry_classification || "NACE 2.1"} vārdnīcas
        </a>
        . Atlase salīdzina avotā norādītos kodus, nepārveidojot to redakciju.
        Var ievadīt arī koda sākumu.
      </p>
      <p>
        CSV lejupielāde ietver visus atlases uzņēmumus, ne tikai redzamos, tajā
        pašā secībā (līdz{" "}
        {number(options?.export_limit ?? DEFAULT_EXPORT_LIMIT)} uzņēmumiem).
        Kolonnās ir pārskata gads un pamats, izvēlētā UR pārskata ID un ieraksta
        izveides datums, VID algas aplēse ar periodu un statusu, avota failu
        kopiju datumi un atlases saite. Nezināmas vērtības paliek tukšas, nevis
        0. Atsevišķa uzņēmuma visu gadu pārskati pieejami uzņēmuma profilā.
      </p>
    </>
  );
}
