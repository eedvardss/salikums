"use client";
import { ArrowUpRight } from "lucide-react";
import {
  WALK_CATEGORIES,
  type TravelMode,
  type WalkPlace,
  type WalkResult,
} from "../lib/map-walk";
import { MapInfoItem } from "./map-info";
import { WalkNetworkNote } from "@design/map-walk-frame";
import styles from "@design/map-walk.module.css";
import type { MapWalk } from "./use-map-walk";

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
  walk,
  result,
}: {
  walk: MapWalk;
  result: WalkResult;
}) {
  const { places, limit, setLimit, minutes, mode, category, selected } = walk;
  return (
    <>
      <CategoryFilter
        result={result}
        category={category}
        onChange={walk.chooseCategory}
      />
      <WalkNetworkNote minutes={minutes} />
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
            onClick={() => walk.selectPlace(place)}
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
          className={styles.more}
          onClick={() => setLimit(limit + SHOW_MORE_STEP)}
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
