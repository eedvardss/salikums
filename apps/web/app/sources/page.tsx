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
          Foto karte:{" "}
          <a href="https://www.lgia.gov.lv/lv/atvertie-dati">
            LĢIA atvērtie dati
          </a>
          , 2007–2008 ortofoto, CC BY 4.0. Vēsturiskie attēli pārprojicēti no
          LKS-92 TM; tie neatspoguļo jaunākās apbūves izmaiņas.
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
