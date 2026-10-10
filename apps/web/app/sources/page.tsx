import Link from "next/link";
import { DataSources } from "@/components/supplemental-sections";
import type { Profile } from "@/lib/types";
import { fetchApi } from "@/lib/api";
export const dynamic = "force-dynamic";
export const metadata = { title: "Datu avoti un aktualitāte" };
export default async function SourcesPage() {
  const response = await fetchApi("sources").catch(() => null);
  const data = response?.ok
    ? ((await response.json()) as {
        sources: Profile["sources"];
        snapshot_at: string;
      })
    : null;
  return (
    <main id="main" className="legal-page">
      <header>
        <h1>Datu avoti un aktualitāte</h1>
        <p>Katram avotam savs tvērums, datums un izmantošanas nosacījumi.</p>
      </header>
      <div className="legal-body sources-body">
        <h2>Finanses un salīdzinājumi</h2>
        <p>
          Finanšu salīdzinājumos izmantojam vienu pārskata gadu, valūtu un
          pārskata veidu. VID ceturkšņu dati ir parādīti atsevišķi. Trūkstoša
          vērtība paliek tukša; publicēta nulle tiek saglabāta.
        </p>
        <p>
          Faila iegūšanas datums nav apliecinājums aktuālajam stāvoklim.
          Neatrasts maksātnespējas, sankciju vai cita reģistra ieraksts
          neapliecina risku neesamību.
        </p>
        <h2>Iestāžu lēmumi, saraksti un atļaujas</h2>
        <p>
          Uzņēmuma lapā, hronoloģijā, sarakstu pārbaudē un atlasē izmantojam
          iestāžu atvērtos datus, kas publicēti ar{" "}
          <a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0</a>{" "}
          licenci:{" "}
          <a href="https://data.gov.lv/dati/dataset/pdb_dd_minalgasmaksataji_odata">
            VID darba devēji ar vidējo algu ≤ minimālā
          </a>
          ,{" "}
          <a href="https://data.gov.lv/dati/dataset/sabiedriska-labuma-organizacijas">
            VID sabiedriskā labuma organizācijas
          </a>
          ,{" "}
          <a href="https://data.gov.lv/dati/dataset/specialas-atlaujas-licences-un-izzinas-darbibam-ar-akcizes-precem">
            VID akcīzes preču speciālās atļaujas
          </a>
          , PTAC{" "}
          <a href="https://data.gov.lv/dati/dataset/melnais-saraksts">
            melnais saraksts
          </a>
          , <a href="https://data.gov.lv/dati/dataset/ptac-lemumi">lēmumi</a> un{" "}
          <a href="https://data.gov.lv/dati/dataset/rakstveida-apnemsanas">
            rakstveida apņemšanās
          </a>
          , IUB <a href="https://data.gov.lv/dati/dataset/sudzibas">sūdzības</a>{" "}
          un UR{" "}
          <a href="https://data.gov.lv/dati/dataset/interest-representatives">
            interešu pārstāvju saraksts
          </a>
          , ZVA{" "}
          <a href="https://data.gov.lv/dati/dataset/farmaceitiskas-darbibas-uznemumu-registrs">
            farmaceitiskās darbības uzņēmumu reģistrs
          </a>
          , PVD{" "}
          <a href="https://data.gov.lv/dati/dataset/pvd-ur">
            uzraudzībai pakļauto uzņēmumu reģistrs
          </a>{" "}
          un SPRK{" "}
          <a href="https://data.gov.lv/dati/dataset/pakalpojumu-sniedzeji">
            regulēto pakalpojumu sniedzēju saraksts
          </a>
          . Latvijas Bankas finanšu tirgus dalībnieku reģistru, VID azartspēļu
          licenču sarakstus un ATD licenču meklētāju neizmantojam: tiem nav
          norādīta atkalizmantošanas licence. Ieraksti sasaistīti pēc precīza
          reģistrācijas numura; IUB sūdzībās numura nav, tāpēc tikai pēc
          viennozīmīga precīza nosaukuma. Fizisku personu ieraksti netiek
          glabāti. Ieraksts nozīmē tikai to, ka iestāde to publicējusi; tas nav
          mūsu vērtējums.
        </p>
        <h2>Preču zīmes un dizainparaugi</h2>
        <p>
          Uzņēmuma lapā rādām Latvijas Republikas Patentu valdes{" "}
          <a href="https://data.gov.lv/dati/dataset/lrpv_dati">
            preču zīmju un dizainparaugu reģistra
          </a>{" "}
          atvērtos datus (
          <a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0</a>;
          atjaunojas reizi nedēļā). Glabājam tikai ierakstus, kuru īpašnieks ir
          juridiska persona Latvijā; fizisku personu īpašnieki, pārstāvji un
          autori netiek glabāti. Īpašnieka reģistrācijas numurs datos nav
          norādīts, tāpēc ieraksts sasaistīts ar uzņēmumu tikai pēc precīza
          nosaukuma (arī agrākā) un juridiskās formas, ja tā atbilst vienam
          uzņēmumam; pārējie netiek sasaistīti. Patentu reģistrā īpašnieku nav,
          tāpēc patentus nerādām. Preču zīmju attēlus Patentu valde atvērtajos
          datos nepublicē. CC0 neietekmē preču zīmju tiesības.
        </p>
        <h2>Vakances</h2>
        <p>
          Uzņēmuma lapas sadaļā «Vakances» rādām divus avotus. Nodarbinātības
          valsts aģentūras atvērto datu kopu{" "}
          <a href="https://data.gov.lv/dati/dataset/vakances">«Vakances»</a> (
          <a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0</a>,
          atjaunojas katru dienu) ar valsts sektora vakancēm un darba devēja
          reģistrācijas numuru. Un{" "}
          <a href="https://mcp-hc.stat.gov.lv/?lang=lv">
            Centrālās statistikas pārvaldes vakanču datubāzi
          </a>{" "}
          (Centrālā statistikas pārvalde,{" "}
          <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>
          ), kurā CSP katru dienu apkopo sludinājumus no nva.gov.lv, cv.lv,
          visidarbi.lv un ss.lv kopš 2025. gada augusta. No CSP datiem glabājam
          tikai strukturētos laukus: amata nosaukumu, algas intervālu, vietu,
          slodzi, datumus, portāla nosaukumu un saiti uz sludinājumu, ja portāls
          to dod. Sludinājumu tekstu, kontaktpersonas, e-pastus un tālruņus
          neglabājam un nerādām; fizisku personu darba devējus izlaižam.
          Uzņēmums sasaistīts, kā to dara CSP: pēc reģistrācijas numura vai
          precīzas reģistrētā nosaukuma sakritības. Sludinājumus, ko CSP
          nesasaistīja, saistām paši: pēc sludinājumā norādītā nosaukuma, ko
          vienoti salīdzinām ar reģistra, bijušajiem, mājaslapu un zīmolu
          nosaukumiem (tikai viena atbilde), un ss.lv sludinājumus, kuros
          norādīts reģistrācijas numurs. Ja sludinājumu ievietojis personāla
          atlases starpnieks (NACE 78.10, 78.20, 78.30 vai tamlīdzīgs
          nosaukums), klientu meklējam sludinājuma tekstā: tekstu lasām tikai
          īslaicīgi, neglabājam un nerādām, un klientu piešķiram tikai tad, ja
          tekstā ir nosaukts viens uzņēmums kopā ar juridisko formu, pēdiņām vai
          reģistrācijas numuru un to apstiprina lokāls lēmumu modelis (Laya,
          Apache-2.0). Šādi sludinājumi apzīmēti «caur …»; starpnieku
          sludinājumi bez nosaukta klienta ir atsevišķā grupā un uzņēmuma
          vakanču skaitā nav ieskaitīti. NVA vakanci, kas ir abos avotos, rādām
          vienu reizi; vienu vakanci, kas izlikta vairākos portālos, skaitām
          katrā. Alga ir tāda, kā to norādījis portāls (vai CSP iegūta no
          sludinājuma); NVA atvērto datu summas līdz 100 € uzskatām par stundas
          likmi. Vakanču skaita vēsture pa mēnešiem nāk no CSP novērojumu
          datumiem.
        </p>
        <h2>Sankciju saraksti</h2>
        <p>
          Uzņēmumu un to personas salīdzinām ar oficiālajiem sarakstiem:{" "}
          <a href="https://data.europa.eu/data/datasets/consolidated-list-of-persons-groups-and-entities-subject-to-eu-financial-sanctions">
            ES finanšu sankciju konsolidētais saraksts
          </a>{" "}
          (Eiropas Komisija,{" "}
          <a href="https://commission.europa.eu/legal-notice_en">
            atkalizmantošanas paziņojums
          </a>
          ),{" "}
          <a href="https://main.un.org/securitycouncil/en/content/un-sc-consolidated-list">
            ANO Drošības padomes konsolidētais saraksts
          </a>{" "}
          (
          <a href="https://www.un.org/en/about-us/terms-of-use">
            ANO lietošanas noteikumi
          </a>
          ),{" "}
          <a href="https://ofac.treasury.gov/sanctions-list-service">
            OFAC SDN un ne-SDN saraksti
          </a>{" "}
          (ASV valdības darbs, publiskais īpašums),{" "}
          <a href="https://www.gov.uk/government/publications/the-uk-sanctions-list">
            AK sankciju saraksts
          </a>{" "}
          (FCDO,{" "}
          <a href="https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/">
            OGL v3.0
          </a>
          ),{" "}
          <a href="https://data.gov.lv/dati/dataset/sankciju-subjektu-lidzekli-un-saimnieciskie-resursi-kas-iesaldeti-latvija">
            FID dati par Latvijā iesaldētiem līdzekļiem
          </a>{" "}
          un{" "}
          <a href="https://data.gov.lv/dati/dataset/sanctions">
            UR informācija par sankciju riskiem
          </a>{" "}
          (<a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0</a>
          ). Katra saraksta datums redzams uzņēmuma lapā.
        </p>
        <p>
          Atbilstību apstiprina tikai sarakstā norādīts Latvijas reģistrācijas
          numurs vai UR sasaiste. Vārda sakritība ir tikai iespējama, un to
          rādām tikai ar apstiprinošu pierādījumu, piemēram, sakrītošu dzimšanas
          datumu. Personu lapās vārda sakritības nerādām.
        </p>
        <h2>Adreses un īpašumi</h2>
        <p>
          Adrešu kontekstu iegūstam no VZD Valsts adrešu reģistra pēc UR
          norādītā adreses koda. Reģistrācija adresē neapliecina īpašumtiesības.{" "}
          <a href="https://data.gov.lv/dati/dataset/varis-atvertie-dati">
            VZD adrešu dati
          </a>{" "}
          · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>
          .
        </p>
        <h2>Vide un emisijas</h2>
        <p>
          Uzņēmuma lapas sadaļā “Vide” rādām VVD datu kopu{" "}
          <a href="https://data.gov.lv/dati/dataset/izsniegtas-atlaujas-un-licences">
            Izsniegtās atļaujas un licences
          </a>{" "}
          (<a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0</a>
          ): A, B un C kategorijas piesārņojošas darbības, atkritumu
          apsaimniekošana un tirdzniecība, zemes dzīļu un derīgo izrakteņu,
          ūdens un dabas resursu atļaujas, aukstuma aģentu licences un
          siltumnīcefekta gāzu emisijas atļaujas. Atļaujas sasaistītas pēc
          operatora reģistrācijas numura; ieraksti bez Latvijas juridiskās
          personas numura netiek glabāti. Eksporti rāda pašreizējo stāvokli,
          nevis izmaiņu vēsturi.
        </p>
        <p>
          Emisijas: Eiropas Komisijas Savienības reģistra publiskie faili —{" "}
          <a href="https://climate.ec.europa.eu/areas-action/carbon-markets/eu-emissions-trading-system-eu-ets/union-registry_en">
            ES ETS pārbaudītās emisijas, bezmaksas kvotas un operatoru saraksts
          </a>{" "}
          (
          <a href="https://commission.europa.eu/legal-notice_en">
            Komisijas atkalizmantošanas paziņojums
          </a>
          , <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>
          ) — un EVA{" "}
          <a href="https://doi.org/10.2909/ff47e25d-5d4c-491d-b9ce-de17ca61fe6d">
            Industrial Reporting
          </a>{" "}
          (E-PRTR objektu izmeši gaisā un ūdenī, atkritumu nodošana;{" "}
          <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>).
          Objektus saistām ar uzņēmumu pēc avota norādītā reģistrācijas numura,
          atļaujas numura vai precīza viennozīmīga nosaukuma; metode redzama pie
          katra objekta. ES ETS aptver tikai tirdzniecības sistēmas darbības
          jomu, E-PRTR — vielas virs ziņošanas sliekšņa; tie nav uzņēmuma
          kopējie izmeši.
        </p>
        <h2>Projekti un publiskā nauda</h2>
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
        <h2>Lauku atbalsts</h2>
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
        <h2>Valsts atbalsts (de minimis)</h2>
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
        <h2>Iepirkumi</h2>
        <p>
          VDAA Elektronisko iepirkumu sistēmas atvērtie dati —{" "}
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
          EIS e-katalogs: VDAA{" "}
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
        <h2>Kartes un teritorijas</h2>
        <p>
          Kartes fons: <a href="https://openfreemap.org/">OpenFreeMap</a>,
          OpenMapTiles un{" "}
          <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>.
          Kadastra kontūras un objektu lauki:{" "}
          <a href="https://www.vzd.gov.lv/lv/inspire">VZD INSPIRE</a>,{" "}
          <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.
          Kontūras pārprojicētas Web Mercator un attēlotas ar caurspīdīgumu.
          Ieraksta versijas datums norādīts objekta panelī; tas var būt senāks
          par pašreizējo situāciju. Mērījumi ir aptuveni un neaizstāj zemes
          robežu plānu. Adreses kods un kadastra apzīmējums ir atšķirīgi
          identifikatori.
        </p>
        <p>
          Objekta paneļa kadastra fakti:{" "}
          <a href="https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atvertie-dati">
            VZD Kadastra informācijas sistēmas atvērtie dati
          </a>{" "}
          (zemes vienības, būves, telpu grupas, nekustamie īpašumi, īpašuma
          tiesību statuss, atzīmes, apgrūtinājumi un kadastrālās vērtības),{" "}
          <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>,
          atjauno reizi nedēļā. Īpašniekiem avotā ir tikai personas veids, bez
          vārdiem. Nodokļa aplēse izmanto likuma “Par nekustamā īpašuma nodokli”
          pamatlikmes; tā nav pašvaldības aprēķins.
        </p>
        <p>
          Darījumu vēsture ēkās un zemes vienībās: VZD Nekustamā īpašuma tirgus
          datu bāzes atvērtie dati —{" "}
          <a href="https://data.gov.lv/dati/dataset/darijumi-ar-telpu-grupam">
            darījumi ar telpu grupām
          </a>
          ,{" "}
          <a href="https://data.gov.lv/dati/dataset/darijumi-ar-zemes-vienibam-un-buvem">
            zemes vienībām un būvēm
          </a>{" "}
          un{" "}
          <a href="https://data.gov.lv/dati/dataset/darijumi-ar-zemes-vienibam">
            zemes vienībām
          </a>
          , <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>
          . Pircējiem un pārdevējiem rādām tikai avotā publicēto juridisko
          statusu un tipu, bez vārdiem. Datu datums redzams objekta panelī.
        </p>
        <p>
          Būvniecība: Būvniecības valsts kontroles biroja BIS atvērtie dati —{" "}
          <a href="https://data.gov.lv/dati/dataset/bis_jlyakg7hgslonjnwyrwc6w">
            būvniecības lietu saraksts
          </a>{" "}
          un{" "}
          <a href="https://data.gov.lv/dati/dataset/bis_tln9s3hrpjlnucmjip9r3g">
            lietu objekti
          </a>{" "}
          (kartes paneļa lietas pēc ēkas vai zemes vienības kadastra
          apzīmējuma), kā arī{" "}
          <a href="https://data.gov.lv/dati/dataset/bis_wq7zpdvxsjck04rrekp-eg">
            būvuzņēmumu saraksts
          </a>
          ,{" "}
          <a href="https://data.gov.lv/dati/dataset/bis_jyjuxga3ihwkq31bv_qznq">
            statusu izmaiņu vēsture
          </a>{" "}
          un{" "}
          <a href="https://data.gov.lv/dati/dataset/bis_trsffj40aqhi52ch4mctsw">
            komersanta darbības rādītāji
          </a>{" "}
          (uzņēmuma lapas sadaļa “Būvniecība”),{" "}
          <a href="https://creativecommons.org/publicdomain/zero/1.0/">
            CC0 1.0
          </a>
          . Avots nepublicē pieteicējus vai īpašniekus; ieceres stadijā esošās
          un ierobežotas pieejamības lietas nav iekļautas. Apjomi un nodarbināto
          skaits ir paša komersanta deklarēti; specialistiem rādām tikai skaitu.
        </p>
        <p>
          Foto karte:{" "}
          <a href="https://www.lgia.gov.lv/lv/atvertie-dati">
            LĢIA atvērtie dati
          </a>
          , 2016–2018 ortofoto (6. cikls), CC BY 4.0, piegāde{" "}
          <a href="https://versatiles.org/sources/">VersaTiles</a>; ārpus
          Latvijas — VersaTiles norādītie avoti (piem., Copernicus Sentinel-2).
          Laika mašīnā: LĢIA 1994.–2008. g. ortofoto (CC BY 4.0) un LNB
          vēsturiskās kartes. Vēsturiskie attēli pārprojicēti no LKS-92 TM; tie
          neatspoguļo jaunākās apbūves izmaiņas.
        </p>
        <p>
          Rīgas 3D dati:{" "}
          <a href="https://georiga.eu/atvertie-dati/lod2/">GEO RĪGA</a> ēku LOD2
          un <a href="https://georiga.eu/atvertie-dati/lod1/">LOD1 modeļi</a>{" "}
          (2021.–2022. g. aerolāzerskenēšana) un{" "}
          <a href="https://georiga.eu/atvertie-dati/digitalais-reljefa-modelis-dtm/">
            digitālais reljefa modelis
          </a>{" "}
          (2022. g. augusts, LAS-2000.5),{" "}
          <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.
          Modeļi vienreiz sagatavoti mūsu serverī: ēkas novietotas uz plakanas
          zemes, augstumi un laukumi aprēķināti no modeļa ģeometrijas, reljefs
          attēlots 1 m režģī. Tie nav kadastra vai būvniecības dati.
        </p>
        <p>
          <a href="https://data.gov.lv/dati/dataset/teritorijas-attstbas-plnoanas-informcijas-sistmas-tapis-eotelpiskie-dati-wms">
            TAPIS plānojuma dati
          </a>
          : funkcionālais zonējums, apgrūtinātās teritorijas un teritorijas ar
          īpašiem noteikumiem. Pieejamais dokumenta nosaukums un datumi redzami
          punkta informācijā. Plānojuma slānis nav pilns ATIS vai zemesgrāmatas
          apgrūtinājumu saraksts. Neatrasts ieraksts nenozīmē, ka teritorijai
          nav ierobežojumu.
        </p>
        <p>
          Kartes kartiņa “Riski un apkārtne” pārbauda zemes vienību vai ēku pret
          jau ielādētiem slāņiem: LVĢMC{" "}
          <a href="https://data.gov.lv/dati/dataset/vides-troksnis">
            trokšņa stratēģiskās kartes
          </a>{" "}
          (2021, CC0) un{" "}
          <a href="https://data.gov.lv/dati/dataset/3-cikla-latvijas-pldu-postjumu-vietu-un-pldu-riska-kartes1">
            plūdu draudu kartes
          </a>
          , VVD{" "}
          <a href="https://data.gov.lv/dati/dataset/66a30fa4-9401-4885-9de0-e2c76dd5f4d4">
            piesārņotās vietas
          </a>{" "}
          (2024. g. oktobris, CC0), Rīgas pašvaldības degradētās būves (CC BY
          4.0), DAP <a href="https://ozols.gov.lv/pub">OZOLS</a> īpaši
          aizsargājamās dabas teritorijas, VZD kadastra apgrūtinājumi (kultūras
          pieminekļi, UNESCO, aizsardzības zonas, applūstošās teritorijas),
          TAPIS un GEO RĪGA zonējums. Signāls nozīmē noteiktu slieksni (piem.,
          Lden ≥ 55 dB vai objekts ≤ 100 m), nevis vērtējumu par īpašuma
          vērtību; “nav konstatēts” — avots teritoriju aptver un ieraksta nav,
          “nav datu šai teritorijai” — avots to neaptver.
        </p>
        <p>
          Meža dati zemes vienībai:{" "}
          <a href="https://data.gov.lv/dati/dataset/meza-valsts-registra-meza-dati">
            VMD Meža valsts reģistrs
          </a>
          , CC0 — nogabalu sugas, vecums, augstums un diametrs. Krāja nav
          reģistra lauks, tā aprēķināta kā šķērslaukums × augstums ×
          veidskaitlis; cirtes vecums salīdzināts ar{" "}
          <a href="https://likumi.lv/ta/id/2825-mezu-likums">
            Meža likuma 9. pantu
          </a>
          . Koksne bieži tiek pārdota atsevišķi no zemes.
        </p>
        <h2>Kartes slāņi: transports, laiks un lauki</h2>
        <p>
          Reisu laiki pieturu logā: Rīgas satiksmes{" "}
          <a href="https://data.gov.lv/dati/lv/dataset/marsrutu-saraksti-rigas-satiksme-sabiedriskajam-transportam">
            maršrutu saraksti
          </a>
          , ATD{" "}
          <a href="https://data.gov.lv/dati/lv/dataset/atd-gtfs">
            autobusu kustības saraksts
          </a>{" "}
          un Vivi{" "}
          <a href="https://data.gov.lv/dati/lv/dataset/iekszemes-dzelzcela-vilcienu-kustibas-saraksts-gtfs-formata">
            vilcienu saraksts
          </a>{" "}
          (GTFS,{" "}
          <a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0</a>
          ). Rādām publicētos plānotos laikus Latvijas laikā ar kalendāra
          izņēmumiem; kavējumu un atcelto reisu nav. Citu pilsētu (Jūrmala,
          Daugavpils u. c.) plūsmām licence nav norādīta, tāpēc tās nav
          izmantotas.
        </p>
        <p>
          Laika slānis:{" "}
          <a href="https://data.gov.lv/dati/lv/dataset/hidrometeorologiskie-noverojumi">
            LVĢMC hidrometeoroloģiskie novērojumi
          </a>{" "}
          (stundas dati par pēdējām 48 stundām, tikai pamata kontrole) un{" "}
          <a href="https://data.gov.lv/dati/lv/dataset/ikmenesa-gaisa-kvalitate">
            ikmēneša gaisa kvalitāte
          </a>{" "}
          (jaunākā publicētā stunda ar datumu; nav tiešraides),{" "}
          <a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0</a>.
          Atjauno pēc pieprasījuma ne biežāk kā reizi stundā.
        </p>
        <p>
          Lauku slāņi:{" "}
          <a href="https://data.gov.lv/dati/lv/dataset/latvijas-meliorcijas-kadastra-karte-wms">
            Latvijas meliorācijas kadastra karte
          </a>
          ,{" "}
          <a href="https://data.gov.lv/dati/lv/dataset/lauku-bloku-eotelpisk-informcija-wms">
            lauku bloki
          </a>{" "}
          un{" "}
          <a href="https://data.gov.lv/dati/lv/dataset/lauku-informcija-wms">
            LAD deklarētie lauki
          </a>{" "}
          (ĢEOLatvija / VRAA,{" "}
          <a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0</a>)
          — tīmekļa kartes servisi, kuru flīzes saglabājam savā serverī un
          atjaunojam ne retāk kā reizi 30 dienās. LAD dati nesatur lauksaimnieku
          vārdus vai numurus. Reljefs visai Latvijai:{" "}
          <a href="https://www.lgia.gov.lv/lv/atvertie-dati">
            LĢIA digitālais reljefa modelis ar 20 m soli
          </a>
          , <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>
          ; ēnojumu aprēķinām paši, modelis nav mainīts. Zemes dzīļu mitruma
          (DTW) slānis nav izmantots — tas nav pieejams kā atvērtie dati.
        </p>
        <h2>Licences</h2>
        <p>
          Uzņēmumu reģistra, VID, EIS, IUB, CFLA, PTAC, BIS, LAD, LVĢMC, DAP,
          VMD, VVD, ATD, NVA un Rīgas satiksmes atvērtie dati:{" "}
          <a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0</a>.
          VZD, LĢIA, CSP, Eiropas Komisijas (ES ETS), EVA (E-PRTR) un Rīgas
          pašvaldības (GEO RĪGA) dati:{" "}
          <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>;
          mēs tos pārveidojam (pārprojicējam, apvienojam pēc identifikatora,
          vienkāršojam), un izmaiņas aprakstītas attiecīgajā slānī vai sadaļā.
          OpenStreetMap dati (kartes fons, DUS, uzlādes vietas, gājēju tīkls): ©
          OpenStreetMap līdzautori,{" "}
          <a href="https://www.openstreetmap.org/copyright">ODbL</a>. LNB
          vēsturiskās kartes: tikai LNB ierakstos atzīmētās kā autortiesībās
          neaizsargātas un pieejamas tīmeklī. Pakomātu atrašanās vietas ir no
          pārvadātāju publiskajām plūsmām, kurām licence nav norādīta; tās rādām
          tikai kartē, bez lejupielādes.
        </p>
        <h2>Uzņēmumu vietnes</h2>
        <p>
          Uzņēmuma vietni, ikonu un saziņas tālruni rādām tikai tad, ja vietnē
          publicēts šī uzņēmuma nosaukums un reģistrācijas numurs. Iespējamās
          vietnes atrodam pēc nosaukuma un{" "}
          <a href="https://commoncrawl.org/">Common Crawl</a> publiskajā arhīvā;
          lapas lejupielādējam, ievērojot vietnes robots.txt. Saturs pieder
          vietnes īpašniekam; rādām tikai saiti, ikonu un tālruni ar avota lapu.
        </p>
        <h2>Programmatūra</h2>
        <p>
          Vietne izmanto atvērtā koda bibliotēkas ar MIT, BSD, ISC un Apache 2.0
          licencēm (piemēram, Next.js, React, MapLibre, deck.gl, Recharts).
          Saišu grafika izkārtojumam izmantots{" "}
          <a href="https://github.com/kieler/elkjs">elkjs</a> ar{" "}
          <a href="https://www.eclipse.org/legal/epl-2.0/">EPL 2.0</a> licenci;
          tā avota kods pieejams projekta lapā.
        </p>
        <h2>Avotu saraksts un kopijas datums</h2>
        {data ? (
          <DataSources sources={data.sources} snapshot={data.snapshot_at} />
        ) : (
          <p role="status">Avotu saraksts īslaicīgi nav pieejams.</p>
        )}
        <nav className="legal-nav">
          <Link href="/data-corrections">Ziņot par kļūdu</Link>
          <Link href="/privacy">Privātuma politika</Link>
        </nav>
      </div>
    </main>
  );
}
