import type { TextSection } from "../text-section";

/** Licences of the data and the software. */
export const licenceNotes: TextSection[] = [
  {
    id: "licences",
    title: "Licences",
    body: (
      <>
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
      </>
    ),
  },
  {
    id: "websites",
    title: "Uzņēmumu vietnes",
    body: (
      <>
        <p>
          Uzņēmuma vietni, ikonu un saziņas tālruni rādām tikai tad, ja vietnē
          publicēts šī uzņēmuma nosaukums un reģistrācijas numurs. Iespējamās
          vietnes atrodam pēc nosaukuma un{" "}
          <a href="https://commoncrawl.org/">Common Crawl</a> publiskajā arhīvā;
          lapas lejupielādējam, ievērojot vietnes robots.txt. Saturs pieder
          vietnes īpašniekam; rādām tikai saiti, ikonu un tālruni ar avota lapu.
        </p>
      </>
    ),
  },
  {
    id: "software",
    title: "Programmatūra",
    body: (
      <>
        <p>
          Vietne izmanto atvērtā koda bibliotēkas ar MIT, BSD, ISC un Apache 2.0
          licencēm (piemēram, Next.js, React, MapLibre, deck.gl, Recharts).
          Saišu grafika izkārtojumam izmantots{" "}
          <a href="https://github.com/kieler/elkjs">elkjs</a> ar{" "}
          <a href="https://www.eclipse.org/legal/epl-2.0/">EPL 2.0</a> licenci;
          tā avota kods pieejams projekta lapā.
        </p>
      </>
    ),
  },
];
