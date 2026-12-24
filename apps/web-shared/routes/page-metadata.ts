import type { Metadata } from "next";

/** Titles and indexing rules of the pages. */

export const siteMetadata: Metadata = {
  title: {
    default: "Salikums — Latvijas uzņēmumu dati",
    template: "%s · Salikums",
  },
  description:
    "Latvijas uzņēmumi, finanšu pārskati un saistības. Pārskatāmi atvērtie dati vienuviet.",
};

/** Lists change with their filters: not indexed, but their links are followed. */
const list = { index: false, follow: true };
/** Pages about people stay out of search engines altogether. */
const personal = { index: false, follow: false };

export const companiesMetadata: Metadata = {
  title: "Uzņēmumu atlase",
  robots: list,
};
export const rankingsMetadata: Metadata = {
  title: "TOP uzņēmumi",
  description:
    "Lielākie uzņēmumi pēc apgrozījuma, peļņas, darbinieku skaita, aktīviem vai pašu kapitāla — nozarē un pašvaldībā, ar dalītām vietām un datu pārklājumu.",
  robots: list,
};

export const peopleMetadata: Metadata = {
  title: "Personu meklēšana",
  description:
    "Meklē personas un apskati to publiskās lomas Latvijas uzņēmumos.",
  robots: personal,
};
export const professionalMetadata: Metadata = {
  title: "Profesionālais pārskats",
  robots: personal,
};
/** The person page adds the name once it is known. */
export const personMetadata = (name?: string): Metadata => ({
  title: name || "Personas pārskats",
  robots: personal,
});

export const contractsMetadata: Metadata = {
  title: "Iepirkumi",
  robots: list,
};
export const contractHistoryMetadata: Metadata = {
  title: "Iepirkuma dokumentu vēsture",
  robots: list,
};
export const openTendersMetadata: Metadata = {
  title: "Atvērtie konkursi · Iepirkumi",
  robots: list,
};
export const procurementMarketMetadata: Metadata = {
  title: "Tirgus · Iepirkumi",
  description:
    "Publisko iepirkumu tirgus pa CPV jomām: līgumi, piegādātāji, pasūtītāji un konkurence.",
};

export const projectsMetadata: Metadata = { title: "Projekti", robots: list };
export const projectMetadata: Metadata = {
  title: "Finansējuma projekts",
  robots: list,
};
export const plannedProcurementsMetadata: Metadata = {
  title: "Projekti uzņēmumiem · Iepirkumu plāni",
  robots: list,
};

export const sourcesMetadata: Metadata = { title: "Datu avoti un aktualitāte" };
export const privacyMetadata: Metadata = { title: "Privātuma politika" };
export const termsMetadata: Metadata = { title: "Lietošanas noteikumi" };
export const cookiesMetadata: Metadata = { title: "Sīkdatnes" };
export const correctionsMetadata: Metadata = { title: "Datu labošana" };
