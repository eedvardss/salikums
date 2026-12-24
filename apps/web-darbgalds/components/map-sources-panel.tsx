import Link from "next/link";
import MapPanelHeader from "./map-panel-header";
import { MAP_LAYERS } from "@shared/lib/map-catalog";
import { PHOTO_MAP } from "@shared/lib/map-imagery";

const external = { target: "_blank", rel: "noreferrer" } as const;

/** Provenance of every map layer source; `vectorCadastre` picks the VZD dataset. */
export default function MapSourcesPanel({
  vectorCadastre,
  onClose,
}: {
  vectorCadastre: boolean;
  onClose: () => void;
}) {
  return (
    <section className="map-sources-panel">
      <MapPanelHeader
        title="Dati un avoti"
        closeLabel="Aizvērt avotus"
        onClose={onClose}
      />
      <p>
        <a href={PHOTO_MAP.sourceUrl} {...external}>
          VersaTiles foto karte
        </a>{" "}
        — Latvijā LĢIA 2016–2018 aerofoto, CC BY 4.0. Ārpus Latvijas attēlu
        avoti un uzņemšanas laiks atšķiras.
      </p>
      <p>
        <a href={MAP_LAYERS.zoning.sourceUrl} {...external}>
          TAPIS
        </a>{" "}
        — zonējums, plānojuma apgrūtinājumi un teritorijas ar īpašiem
        noteikumiem. Pārbaudi konkrētā dokumenta statusu un noteikumus. Slāņa
        tukšums neapliecina ierobežojumu neesamību.
      </p>
      <p>
        <a href="https://openfreemap.org/" {...external}>
          OpenFreeMap
        </a>{" "}
        un{" "}
        <a href="https://www.openstreetmap.org/copyright" {...external}>
          OpenStreetMap
        </a>{" "}
        — kartes fons.
      </p>
      <p>
        <a
          href="https://data.gov.lv/dati/dataset/varis-atvertie-dati"
          {...external}
        >
          VZD adrešu reģistrs
        </a>{" "}
        — oficiālie adrešu punkti, CC BY 4.0. Uzņēmumi piesaistīti pēc UR
        adreses koda.
      </p>
      <p>
        <a
          href={
            vectorCadastre
              ? "https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atverti-telpiskie-dati"
              : "https://www.vzd.gov.lv/lv/inspire"
          }
          {...external}
        >
          VZD INSPIRE
        </a>{" "}
        — zemes vienību un ēku slāņi, CC BY 4.0. Objekta panelī norādīta
        ieraksta versija; dati var būt senāki par pašreizējo situāciju.
      </p>
      <p>
        <a href="https://georiga.eu/atvertie-dati/" {...external}>
          GEO RĪGA atvērtie dati
        </a>{" "}
        — Rīgas pašvaldības slāņi (apkaimes, pašvaldības īpašumi un darījumi,
        plānojumi, sarkanās līnijas, būves, energoefektivitāte, troksnis u.c.),
        3D realitātes modelis, ēku LOD2 un LOD1 modeļi (2021.–2022. g.
        aerolāzerskenēšana) un digitālais reljefa modelis (2022. g. augusts), ©
        GEO RĪGA, CC BY 4.0. Rādīti no mūsu servera; katra slāņa avota datums ir
        tā aprakstā. 3D ēkas novietotas uz plakanas zemes; augstumi ir modeļa,
        nevis kadastra dati.
      </p>
      <p>
        <a href={MAP_LAYERS.melioration.sourceUrl} {...external}>
          Meliorācijas kadastrs
        </a>
        ,{" "}
        <a href={MAP_LAYERS.fieldBlocks.sourceUrl} {...external}>
          LAD lauku bloki
        </a>{" "}
        un{" "}
        <a href={MAP_LAYERS.declaredFields.sourceUrl} {...external}>
          deklarētie lauki
        </a>{" "}
        — ĢEOLatvija / VRAA servisi, CC0; flīzes saglabātas mūsu serverī.
        Reljefs visai Latvijai —{" "}
        <a href={MAP_LAYERS.reliefLatvia.sourceUrl} {...external}>
          LĢIA 20 m digitālais reljefa modelis
        </a>
        , CC BY 4.0, ēnojums aprēķināts mūsu serverī. Reisu laiki pieturu logā —
        Rīgas satiksmes, ATD un Vivi publicētie saraksti (CC0), bez kavējumiem.
      </p>
      <p>
        Citi slāņi — LVĢMC, DAP, VMD, BIS, ATD, Rīgas satiksme (CC0); VZD
        darījumi un kadastrs, CSP iedzīvotāju režģis (CC BY 4.0); DUS, uzlādes
        vietas un gājēju tīkls © OpenStreetMap līdzautori (ODbL); internets —
        SPRK Platjoslas karte; pakomāti — pārvadātāju publiskās plūsmas (bez
        licences, tikai attēlošanai); ūdens maksājumu parādi — SIA “Rīgas ūdens”
        vēsturisks pārskats, datēts pēc paša pārskata (bez licences). Katra
        slāņa avots ir kartes atsaucē un slāņa aprakstā.
      </p>
      <p>Mērījumi ir aptuveni. Kartes kontūras neaizstāj zemes robežu plānu.</p>
      <Link href="/sources">Visi datu avoti un aktualitāte ↗</Link>
      <Link href="/privacy">Privātums</Link>
    </section>
  );
}
