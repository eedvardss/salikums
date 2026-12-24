import { ChevronDown } from "lucide-react";
import { date } from "@shared/lib/format";
import type { RankingResult } from "@shared/lib/rankings";
import type { RankingOptions } from "@shared/components/rankings/use-company-rankings";

/** "Par datiem": how ranks, figures, industries and municipalities are decided. */
export default function RankingsDataNote({
  options,
  municipalityCodeSource,
}: {
  options: RankingOptions | null;
  /** Where the shown ranking read its municipality codes. */
  municipalityCodeSource?: RankingResult["basis"]["municipality_code_source"];
}) {
  return (
    <details className="browse-method company-data-note">
      <summary>
        Par datiem <ChevronDown size={12} aria-hidden="true" />
      </summary>
      <p>
        Vietas piešķirtas pēc standarta sacensību principa: vienādām vērtībām ir
        vienāda vieta, nākamā vieta tiek izlaista (1, 2, =2, 4). Dalītu vietu
        apzīmē „=”. Vienādu vērtību secība ir pēc reģistrācijas numura un neko
        neizsaka. Sarakstā ir līdz {options?.max_limit ?? 100} uzņēmumiem.
      </p>
      <p>
        Rādītāji ir no izvēlētā kalendārā gada pēdējā iesniegtā individuālā gada
        pārskata EUR. Konsolidētie pārskati, citas valūtas un pārskati par citu
        periodu netiek salīdzināti. Trūkstoša vērtība netiek aizstāta ar nulli,
        un šādi uzņēmumi netiek ierindoti; nulle ir vērtība. Peļņa ir peļņa vai
        zaudējumi pēc uzņēmumu ienākuma nodokļa; darbinieki — pārskatā
        norādītais vidējais skaits. Daļa kohortā ir uzņēmuma vērtība pret visu
        ierindoto kohortas uzņēmumu summu (apgrozījumam, aktīviem un
        darbiniekiem; peļņai un pašu kapitālam, kas var būt negatīvi, daļu
        nerēķinām). Josla salīdzina daļu ar lielāko daļu sarakstā.
      </p>
      <p>
        Nozare ir VID norādītais pamatdarbības NACE kods no uzņēmuma jaunākā VID
        gada nodokļu ieraksta
        {options?.classification_years.length === 2
          ? ` (${options.classification_years[0]}.–${options.classification_years[1]}. gads)`
          : ""}
        , nevis no izvēlētā pārskata gada. Klasifikatora redakcija avotā nav
        norādīta; kodi netiek pārveidoti. Nosaukumi ir no{" "}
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
        . Uzņēmumi bez VID ieraksta nav nevienā nozarē.
      </p>
      <p>
        Pašvaldību nosaka VID norādītais juridiskās adreses ATVK kods no tā paša
        VID ieraksta (pirmie trīs cipari apzīmē valstspilsētu vai novadu), nevis
        adreses teksts. Ja uzņēmums pēc tam mainījis adresi, pašreizējā adrese
        var būt citā pašvaldībā. Pašvaldības nosaukums ņemts no UR juridiskajām
        adresēm ar šo kodu un rādīts, ja tam atbilst vismaz 80 % adrešu.
        Uzņēmumi bez VID ATVK koda neparādās nevienas pašvaldības sarakstā.
        {municipalityCodeSource === "source_records"
          ? " Atlases indekss vēl nav pārbūvēts, tāpēc kods šobrīd tiek nolasīts tieši no VID ieraksta: rezultāts ir tas pats, tikai ielāde ir lēnāka."
          : ""}
      </p>
      <p>
        „Aktīvie” ir uzņēmumi, kas reģistrā ir aktīvi datu kopijas brīdī. „Visi
        statusi” iekļauj arī likvidētos un citādi neaktīvos uzņēmumus, kas
        iesnieguši attiecīgā gada pārskatu.
      </p>
      <p>
        Vietējā uzņēmumu datu kopija: {date(options?.snapshot_at)}.{" "}
        <a
          href="https://data.gov.lv/dati/dataset/gada-parskati"
          target="_blank"
          rel="noreferrer"
        >
          UR gada pārskati ↗
        </a>{" "}
        ·{" "}
        <a
          href="https://data.gov.lv/dati/dataset/komersantu-ieprieksejos-tris-taksacijas-gados-samaksato-vid-administreto-nodoklu-kopsummas"
          target="_blank"
          rel="noreferrer"
        >
          VID gada nodokļu dati (NACE, ATVK) ↗
        </a>
      </p>
    </details>
  );
}
