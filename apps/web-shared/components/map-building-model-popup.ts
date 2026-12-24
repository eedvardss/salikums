import type { Map as MapLibreMap } from "maplibre-gl";
import * as maplibregl from "maplibre-gl";
import styles from "@design/map-buildings-3d.module.css";
import { date } from "@shared/lib/format";
import {
  GEORIGA_PAGES,
  lod1Facts,
  lod2Facts,
  type Fact,
  type Lod2Building,
} from "@shared/lib/map-georiga-3d";

const HEIGHT = "Augstums";

function element(tag: string, text: string) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

/** The height as the title, the other facts below it, then provenance. */
function factsBody(heading: string, facts: Fact[], note: string, url: string) {
  const list = document.createElement("dl");
  for (const fact of facts)
    if (fact.label !== HEIGHT)
      list.append(element("dt", fact.label), element("dd", fact.value));
  const link = document.createElement("a");
  link.href = url;
  link.target = "_blank";
  link.rel = "noreferrer";
  link.textContent = "Avots ↗";
  const provenance = document.createElement("small");
  provenance.append(`${note} `, link);
  const height = facts.find((fact) => fact.label === HEIGHT)?.value ?? "—";
  const body = document.createElement("div");
  body.className = styles.popup;
  body.append(
    element("span", heading),
    element("strong", height),
    list,
    provenance,
  );
  return body;
}

const modifiedNote = (modified: string | null | undefined) =>
  modified ? `, datne ${date(modified)}` : ".";

export const lod2PopupBody = (building: Lod2Building) =>
  factsBody(
    "Ēkas augstums · GEO RĪGA LOD2",
    lod2Facts(building),
    `Aprēķināts no modeļa ģeometrijas (2021./2022. g. aerolāzerskenēšana)${modifiedNote(building.source?.modified)}`,
    GEORIGA_PAGES.lod2,
  );

export const lod1PopupBody = (
  properties: Record<string, unknown>,
  sourceModified: string | null | undefined,
) =>
  factsBody(
    "Ēkas augstums · GEO RĪGA LOD1",
    lod1Facts(properties),
    `Bloku modelis no LĢIA 2021. g. aerolāzerskenēšanas${modifiedNote(sourceModified)}`,
    GEORIGA_PAGES.lod1,
  );

export function failedPopupBody() {
  const body = element("div", "Ēkas datus neizdevās ielādēt.");
  body.className = styles.popup;
  return body;
}

/** One popup at a time on this map. */
export function createBuildingPopup(map: MapLibreMap) {
  let popup: maplibregl.Popup | null = null;
  return {
    show(body: HTMLElement, at: [number, number]) {
      popup?.remove();
      popup = new maplibregl.Popup({ maxWidth: "300px" })
        .setLngLat(at)
        .setDOMContent(body)
        .addTo(map);
    },
    remove: () => popup?.remove(),
  };
}
