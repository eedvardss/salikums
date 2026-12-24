import type { TextSection } from "../text-section";

/** Sources of the company page: registers, decisions, permits and addresses. */
export const companyNotes: TextSection[] = [
  {
    id: "finances",
    title: "Finanses un salīdzinājumi",
    body: (
      <>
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
      </>
    ),
  },
  {
    id: "registers",
    title: "Iestāžu lēmumi, saraksti un atļaujas",
    body: (
      <>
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
      </>
    ),
  },
  {
    id: "trademarks",
    title: "Preču zīmes un dizainparaugi",
    body: (
      <>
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
      </>
    ),
  },
  {
    id: "vacancies",
    title: "Vakances",
    body: (
      <>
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
      </>
    ),
  },
  {
    id: "sanctions",
    title: "Sankciju saraksti",
    body: (
      <>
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
      </>
    ),
  },
  {
    id: "addresses",
    title: "Adreses un īpašumi",
    body: (
      <>
        <p>
          Adrešu kontekstu iegūstam no VZD Valsts adrešu reģistra pēc UR
          norādītā adreses koda. Reģistrācija adresē neapliecina īpašumtiesības.{" "}
          <a href="https://data.gov.lv/dati/dataset/varis-atvertie-dati">
            VZD adrešu dati
          </a>{" "}
          · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>
          .
        </p>
      </>
    ),
  },
  {
    id: "environment",
    title: "Vide un emisijas",
    body: (
      <>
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
      </>
    ),
  },
];
