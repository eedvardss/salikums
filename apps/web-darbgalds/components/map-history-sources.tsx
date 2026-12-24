import { date as formatDate } from "@shared/lib/format";
import {
  ARCHIVES_VERIFIED_AT,
  HISTORIC_MAPS,
  scaleLabel,
  type HistoricMap,
} from "@shared/lib/map-history-catalog";

const ARCHIVE_COUNT = HISTORIC_MAPS.filter(
  (map) => map.type === "archive",
).length;
const PHOTO_COUNT = HISTORIC_MAPS.length - ARCHIVE_COUNT;
const LAST_VERIFIED = ARCHIVES_VERIFIED_AT && formatDate(ARCHIVES_VERIFIED_AT);

/** Provenance, rights and coverage of the maps on screen. */
export function HistorySources({ maps }: { maps: HistoricMap[] }) {
  return (
    <section className="tm-sources">
      <h3>Avoti un pārklājums</h3>
      {maps.map((map, index) => (
        <section key={index}>
          <b>
            {index ? "Labā" : "Kreisā"}: {map.date} · {map.name}
          </b>
          {map.title && (
            <p className="tm-source-title">
              Avota nosaukums: {map.title}
              {map.type === "archive"
                ? ` · Mērogs: ${scaleLabel(map.scale) ?? "nav norādīts"}`
                : ""}
            </p>
          )}
          <p>{map.coverage}</p>
          <a href={map.source} target="_blank" rel="noreferrer">
            {map.provider} · avota ieraksts
          </a>
          <p>
            {map.rights}
            {map.access ? `. ${map.access}.` : ""}
          </p>
        </section>
      ))}
      <p>
        Kvadrātiekavas gados saglabā avota datējuma nenoteiktību. Plāna
        izdošanas gads nav visu tajā attēloto objektu datums. Ortofoto cikls nav
        precīzs katra fragmenta uzņemšanas datums.
      </p>
      <details>
        <summary>Izpētītās kolekcijas</summary>
        <p>
          {ARCHIVE_COUNT} LNB ģeoreferencētās kartes un {PHOTO_COUNT} LĢIA
          ortofoto kolekcijas. Katras LNB kartes ierakstā pārbaudīts tīmekļa
          pieejamības un autortiesību statuss, un tās WMS atbild ar attēlu
          (pārbaudīts {LAST_VERIFIED ?? "nav zināms"}).
        </p>
        <p>
          LĢIA 2010–2011 un 2013–2015 ir atvērti lejupielādei; to publicētajiem
          WMS vajadzīga autorizācija. Tie šeit vēl nav pieslēgti. GEO RĪGA
          papildu kolekcijas izpētītas, bet nav pieslēgtas bez pārbaudītiem
          katras kolekcijas nosacījumiem.
        </p>
        <a
          href="https://kartes.lndb.lv/viewer"
          target="_blank"
          rel="noreferrer"
        >
          LNB pilnais karšu pārlūks
        </a>
        <br />
        <a href="https://georiga.eu/" target="_blank" rel="noreferrer">
          GEO RĪGA
        </a>
      </details>
    </section>
  );
}

/** The strip under the maps: a hint about what is drawn, and the attribution. */
export function HistoryAttribution({
  leftMap,
  rightMap,
  compare,
}: {
  leftMap: HistoricMap;
  rightMap: HistoricMap;
  compare: boolean;
}) {
  const hasCoverageGaps =
    leftMap.type !== "photo" || (compare && rightMap.type !== "photo");
  return (
    <div className="tm-bottom">
      <span className={hasCoverageGaps ? "tm-gap-legend" : undefined}>
        {hasCoverageGaps
          ? "Svītrots — ārpus kartes pārklājuma"
          : "Velc dalījumu · pārvieto un pietuvini karti"}
      </span>
      <a href={leftMap.source} target="_blank" rel="noreferrer">
        {leftMap.provider}
      </a>
      <a href={rightMap.source} target="_blank" rel="noreferrer">
        {rightMap.provider}
        {rightMap.type === "photo" ? " / VersaTiles" : ""}
      </a>
      {[leftMap, rightMap].some((map) => map.rights === "CC BY 4.0") && (
        <a
          href="https://creativecommons.org/licenses/by/4.0/"
          target="_blank"
          rel="noreferrer"
        >
          CC BY 4.0
        </a>
      )}
    </div>
  );
}
