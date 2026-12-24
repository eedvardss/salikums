"use client";
import { ArrowUpRight } from "lucide-react";
import {
  WALK_CATEGORIES,
  type TravelMode,
  type WalkPlace,
  type WalkResult,
} from "@shared/lib/map-walk";
import { MapInfoItem } from "@shared/components/map-info";
import styles from "./map-walk.module.css";

const SHOW_MORE_STEP = 20;

export const totalPlaces = (result: WalkResult) =>
  Object.values(result.counts).reduce((sum, count) => sum + count, 0);
export const travelTime = (place: WalkPlace) =>
  `~${Math.max(1, Math.ceil(place.minutes))} min`;

function CategoryFilter({
  result,
  category,
  onChange,
}: {
  result: WalkResult;
  category: string;
  onChange: (category: string) => void;
}) {
  return (
    <div className={styles.categories} aria-label="Sasniedzamo vietu veids">
      <button aria-pressed={!category} onClick={() => onChange("")}>
        Visas <b>{totalPlaces(result)}</b>
      </button>
      {Object.entries(WALK_CATEGORIES).map(([key, { label, color }]) => (
        <button
          key={key}
          aria-pressed={category === key}
          onClick={() => onChange(key)}
        >
          <i style={{ background: color }} />
          {label} <b>{result.counts[key] ?? 0}</b>
        </button>
      ))}
    </div>
  );
}

function WalkMethod({
  result,
  mode,
}: {
  result: WalkResult;
  mode: TravelMode;
}) {
  return (
    <MapInfoItem title="15 min · maršruts un precizitāte" order={20}>
      <p>
        {mode === "car"
          ? "Aprēķins pa OpenStreetMap autoceļu tīklu, ņemot vērā ceļu veidu, norādīto ātrumu un vienvirziena ielas. Bez satiksmes, luksoforu, pagriezienu aizliegumu un stāvvietas meklēšanas modelēšanas. Pēdējais posms līdz vietai — kājām."
          : "Aprēķins pa vietējo OpenStreetMap gājēju ceļu tīklu ar ātrumu 4,8 km/h; kāpnes lēnāk. Izslēgti kā gājējiem aizliegti vai privāti atzīmētie ceļi. Pārvietošanās ierobežojumi, luksofori, reljefs un vietu darba laiks pilnībā netiek modelēti."}
      </p>
      <p>
        Sākumpunkta piesaiste ceļam: {result.connectorMeters} m. Piesaiste līdz
        vietas kartētajam punktam ir aptuvena; ieeja var būt citur. Nav
        garantēta pieejamība cilvēkiem ar kustību traucējumiem. Nekartētas
        vietas sarakstā neparādās.
      </p>
      <p>
        Dati: {result.source.updatedAt?.slice(0, 10)} · {result.source.licence}
      </p>
      <a href={result.source.url} target="_blank" rel="noreferrer">
        OpenStreetMap / Geofabrik ↗
      </a>
    </MapInfoItem>
  );
}

/** The reachable places: category filter, list, and how the result was computed. */
export default function MapWalkResults({
  result,
  places,
  minutes,
  mode,
  category,
  selected,
  limit,
  onCategoryChange,
  onSelect,
  onLimitChange,
}: {
  result: WalkResult;
  /** The result's places in the chosen category. */
  places: WalkPlace[];
  minutes: number;
  mode: TravelMode;
  category: string;
  selected: WalkPlace | null;
  limit: number;
  onCategoryChange: (category: string) => void;
  onSelect: (place: WalkPlace) => void;
  onLimitChange: (limit: number) => void;
}) {
  return (
    <>
      <CategoryFilter
        result={result}
        category={category}
        onChange={onCategoryChange}
      />
      <p className="map-caption">
        Zaļganie ceļi kartē — sasniedzami {minutes} minūtēs. Izvēlies vietu, lai
        redzētu ceļu līdz tai.
      </p>
      {!places.length && (
        <p className="map-caption">
          Šajā kategorijā nav kartētu vietu {minutes} minūtēs.
        </p>
      )}
      <div className={styles.results}>
        {places.slice(0, limit).map((place) => (
          <button
            key={place.id}
            aria-pressed={selected?.id === place.id}
            onClick={() => onSelect(place)}
          >
            <span>
              <strong>{place.title}</strong>
              <small>{WALK_CATEGORIES[place.category]?.label}</small>
            </span>
            <b>{travelTime(place)}</b>
          </button>
        ))}
      </div>
      {places.length > limit && (
        <button
          type="button"
          className="button"
          onClick={() => onLimitChange(limit + SHOW_MORE_STEP)}
        >
          Rādīt vēl {Math.min(SHOW_MORE_STEP, places.length - limit)}
        </button>
      )}
      {selected && (
        <a
          className={styles.sourceLink}
          href={selected.url}
          target="_blank"
          rel="noreferrer"
        >
          {selected.title} · OpenStreetMap <ArrowUpRight size={14} />
        </a>
      )}
      {result.limited && (
        <p className="map-caption">Parādītas 400 tuvākās vietas.</p>
      )}
      <WalkMethod result={result} mode={mode} />
    </>
  );
}
