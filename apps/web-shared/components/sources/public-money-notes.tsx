import type { TextSection } from "../text-section";

/** Sources of public money: projects, support and procurement. */
export const publicMoneyNotes: TextSection[] = [
  {
    id: "projects",
    title: "Projekti un publiskā nauda",
    body: (
      <>
        <p>
          <a href="https://data.gov.lv/dati/dataset/eiropas-savienibas-fondu-21-27-perioda-lidzfinansetie-projekti">
            CFLA projektu dati
          </a>{" "}
          papildina projektu saņēmēju, partneru, izpildītāju, maksājumu un
          rādītāju skatījumu. Iepirkumu plāni nav atvērtu konkursu saraksts;
          plānotais izsludināšanas datums nav pieteikšanās termiņš. Projektu
          maksājumu avots neidentificē katra izpildītāja saņemto summu. Konkrētā
          datne, licence un kopijas datums norādīti attiecīgajā skatā.
        </p>
      </>
    ),
  },
  {
    id: "rural-support",
    title: "Lauku atbalsts",
    body: (
      <>
        <p>
          Lauku atbalsta dienesta (LAD){" "}
          <a href="https://data.gov.lv/dati/dataset/lauku-atbalsta-dienesta-maksajumu-sanemeji">
            maksājumu saņēmēju saraksti
          </a>{" "}
          (<a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0</a>
          ): ES fondu (ELGF, ELFLA) izmaksas par pēdējo finanšu gadu, atbalsts
          nelabvēlīgu klimatisko apstākļu seku mazināšanai kārtējā gadā un
          EJZF/EJZAF apstiprinātie projekti. LAD reģistrācijas numurus
          nepublicē, tāpēc ieraksts sasaistīts ar uzņēmumu tikai pēc precīza
          nosaukuma un pašvaldības (projektu sarakstos — pasta indeksa), ja tas
          ir viennozīmīgi. Fizisko personu saņēmēji netiek glabāti. Šie dati
          netiek summēti ar ES fondu projektiem (CFLA) vai iepirkumiem.{" "}
          <a href="https://eps.lad.gov.lv/payment_recipients">
            LAD saņēmēju meklētājs
          </a>
          .
        </p>
      </>
    ),
  },
  {
    id: "state-aid",
    title: "Valsts atbalsts (de minimis)",
    body: (
      <>
        <p>
          Finanšu ministrijas de minimis atbalsta uzskaites sistēmas eksports —{" "}
          <a href="https://data.gov.lv/dati/dataset/pieskirtais-de-minimis-atbalsts-latvija">
            Piešķirtais de minimis atbalsts Latvijā
          </a>{" "}
          (<a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0</a>
          ). Tajā ir atbalsts, ko sniedzēji (ALTUM, LIAA, LAD, NVA, pašvaldības
          u. c.) piešķīruši kārtējā un divos iepriekšējos fiskālajos gados;
          ieraksts sasaistīts ar uzņēmumu pēc reģistrācijas numura. Fizisko
          personu saņēmēji netiek glabāti. Datu kopas metadatos norādīts 2023.
          gads, bet eksports satur arī jaunākos ierakstus; lapā redzams eksporta
          saņemšanas datums.{" "}
          <a href="https://deminimis.fm.gov.lv/public/mekletajs">
            Finanšu ministrijas meklētājs
          </a>
          .
        </p>
      </>
    ),
  },
  {
    id: "procurement",
    title: "Iepirkumi",
    body: (
      <>
        <p>
          IUB Elektronisko iepirkumu sistēmas atvērtie dati —{" "}
          <a href="https://data.gov.lv/dati/dataset/iepirkumu-rezultatu-datu-grupa">
            rezultāti
          </a>
          ,{" "}
          <a href="https://data.gov.lv/dati/dataset/izsludinato-iepirkumu-datu-grupa">
            izsludinātie iepirkumi
          </a>
          ,{" "}
          <a href="https://data.gov.lv/dati/dataset/iepirkumu-grozijumu-datu-grupa">
            grozījumi
          </a>{" "}
          un{" "}
          <a href="https://data.gov.lv/dati/dataset/iepirkumu-piedavajumu-atversanu-datu-grupa">
            piedāvājumu atvēršana
          </a>
          , kā arī Iepirkumu uzraudzības biroja{" "}
          <a href="https://data.gov.lv/dati/dataset/publisko-iepirkumu-pazinojumi">
            publisko iepirkumu paziņojumi
          </a>{" "}
          (eForms),{" "}
          <a href="https://creativecommons.org/publicdomain/zero/1.0/">
            CC0 1.0
          </a>
          . Atvērts ir konkurss, kura termiņš (Latvijas laikā) vēl nav pagājis;
          jaunākais grozījums vai paziņojuma versija aizstāj iepriekšējo. Dalība
          un uzvaras sasaistītas tikai pēc iepirkuma ID, daļas un reģistrācijas
          numura. Fiziskas personas un ārvalstu pretendenti netiek identificēti.
        </p>
        <p>
          Līgumi ārpus EIS: IUB{" "}
          <a href="https://data.gov.lv/dati/dataset/publisko-iepirkumu-pazinojumi">
            rezultātu paziņojumi
          </a>{" "}
          (eForms, kopš 2023. gada 25. oktobra),{" "}
          <a href="https://creativecommons.org/publicdomain/zero/1.0/">
            CC0 1.0
          </a>
          . Līgums netiek rādīts, ja EIS līgumu datos ir tas pats iepirkuma ID
          vai paziņojums; katrai rindai norādīts avots. Summa ir uzvarējušā
          piedāvājuma vērtība; ietvara līgumu kopīgais maksimums netiek summēts.
          Fiziskas personas un ārvalstu uzvarētāji netiek identificēti.
        </p>
        <p>
          EIS e-katalogs: IUB{" "}
          <a href="https://data.gov.lv/dati/dataset/pirkuma-pasutijumu-datu-grupa">
            pirkuma pasūtījumi
          </a>{" "}
          un{" "}
          <a href="https://data.gov.lv/dati/dataset/piegazu-datu-grupa">
            piegādes
          </a>
          ,{" "}
          <a href="https://creativecommons.org/publicdomain/zero/1.0/">
            CC0 1.0
          </a>
          . Rādām tikai gada kopsummas pa katalogiem un darījuma partneriem (bez
          PVN, pēdējie pieci gadi). Tie nav iepirkumu līgumi, un pasūtījumi ar
          piegādēm netiek summēti ne savā starpā, ne ar līgumiem.
        </p>
        <p>
          Nozares etaloni ir mūsu aprēķini no salīdzināmiem UR pārskatiem.
          “Pirms un pēc” salīdzina pilnus pārskatu periodus ap norādīto datumu;
          tas nenosaka izmaiņu cēloni. Līgumu vēsture savieno tikai avotā
          identificētus saistītus dokumentus, saglabājot atšķirīgus publicētos
          stāvokļus.
        </p>
      </>
    ),
  },
];
