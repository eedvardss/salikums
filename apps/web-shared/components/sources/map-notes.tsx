import type { TextSection } from "../text-section";

/** Sources of the map and its layers. */
export const mapNotes: TextSection[] = [
  {
    id: "maps",
    title: "Kartes un teritorijas",
    body: (
      <>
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
      </>
    ),
  },
  {
    id: "map-layers",
    title: "Kartes slāņi: transports, laiks un lauki",
    body: (
      <>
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
      </>
    ),
  },
];
