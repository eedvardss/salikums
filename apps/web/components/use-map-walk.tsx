"use client";
import { useEffect, useState } from "react";
import type { Map as MapLibreMap, MapMouseEvent } from "maplibre-gl";
import {
  cachedWalk,
  drawWalkNetwork,
  drawWalkPlaces,
  drawWalkRoute,
  fetchWalk,
  fitWalkRoute,
  installWalkLayers,
  readWalkUrl,
  showWalkLayers,
  WALK_PLACES_LAYER,
  writeWalkUrl,
  type Position,
  type TravelMode,
  type WalkPlace,
  type WalkResult,
} from "@shared/lib/map-walk";
import MapWalkPanel from "./map-walk-panel";
import MapWalkResults from "./map-walk-results";

const REQUEST_DELAY_MS = 250;
const INITIAL_LIMIT = 10;

const placesIn = (result: WalkResult | null, category: string) =>
  (result?.items ?? []).filter(
    (place) => !category || place.category === category,
  );

/** Requests the reachable area once the trip has stopped changing. */
function useWalkResult(
  origin: Position | null,
  open: boolean,
  minutes: number,
  mode: TravelMode,
  onRequest: () => void,
) {
  const [result, setResult] = useState<WalkResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!origin || !open) return;
    const query = { origin, minutes, mode };
    const controller = new AbortController();
    let live = true;
    setError("");
    onRequest();
    const cached = cachedWalk(query);
    if (cached) {
      setResult(cached);
      setBusy(false);
      return;
    }
    setBusy(true);
    setResult(null);
    const load = async () => {
      try {
        const loaded = await fetchWalk(query, controller.signal);
        if (live) setResult(loaded);
      } catch (failure) {
        if (live)
          setError(
            failure instanceof Error ? failure.message : "Aprēķins neizdevās.",
          );
      } finally {
        if (live) setBusy(false);
      }
    };
    const timer = window.setTimeout(() => void load(), REQUEST_DELAY_MS);
    return () => {
      window.clearTimeout(timer);
      live = false;
      controller.abort();
    };
  }, [origin, open, attempt, minutes, mode]);
  return { result, busy, error, retry: () => setAttempt(attempt + 1) };
}

/** Keeps the installed walk layers in step with the panel. */
function useWalkLayers(
  map: MapLibreMap | null,
  open: boolean,
  origin: Position | null,
  result: WalkResult | null,
  category: string,
  selected: WalkPlace | null,
) {
  useEffect(() => {
    if (map) showWalkLayers(map, open);
  }, [map, open]);
  useEffect(() => {
    if (map) drawWalkNetwork(map, result?.network, origin);
  }, [map, result, origin]);
  useEffect(() => {
    if (map) drawWalkPlaces(map, placesIn(result, category));
  }, [map, result, category]);
  useEffect(() => {
    if (map) drawWalkRoute(map, selected);
  }, [map, selected]);
}

/** "15 min": what is reachable on foot or by car, kept in the URL and drawn on the map. */
export function useMapWalk(map: MapLibreMap | null) {
  const [restored] = useState(() =>
    readWalkUrl(typeof window === "undefined" ? "" : window.location.search),
  );
  const [minutes, setMinutes] = useState(restored.minutes);
  const [mode, setMode] = useState<TravelMode>(restored.mode);
  const [open, setOpen] = useState(!!restored.origin);
  const [origin, setOrigin] = useState<Position | null>(restored.origin);
  const [picking, setPicking] = useState(false);
  const [category, setCategory] = useState("");
  const [selected, setSelected] = useState<WalkPlace | null>(null);
  const [limit, setLimit] = useState(INITIAL_LIMIT);
  const [compact, setCompact] = useState(false);

  function resetList() {
    setSelected(null);
    setLimit(INITIAL_LIMIT);
  }

  useEffect(
    () => writeWalkUrl(open, origin, minutes, mode),
    [open, origin, minutes, mode],
  );
  useEffect(() => {
    if (map) installWalkLayers(map);
  }, [map]);
  const { result, busy, error, retry } = useWalkResult(
    origin,
    open,
    minutes,
    mode,
    resetList,
  );

  function activate(at?: Position) {
    setOpen(true);
    if (at) {
      setOrigin(at);
      setPicking(false);
    } else if (!origin) setPicking(true);
  }

  function selectPlace(place: WalkPlace) {
    const mobile = window.matchMedia("(max-width: 800px)").matches;
    setSelected(place);
    if (mobile) setCompact(true);
    if (map)
      fitWalkRoute(
        map,
        place.route,
        // On a phone the route stays below the panel covering the top.
        mobile
          ? {
              top: Math.min(320, map.getContainer().clientHeight / 2),
              bottom: 48,
              left: 24,
              right: 24,
            }
          : undefined,
      );
  }

  // While open, a map click picks a drawn place or moves the origin.
  useEffect(() => {
    if (!map || !open) return;
    function click(event: MapMouseEvent) {
      (
        event.originalEvent as MouseEvent & { priceMapSkip?: boolean }
      ).priceMapSkip = true;
      if (!picking && result) {
        const feature = map!.queryRenderedFeatures(event.point, {
          layers: [WALK_PLACES_LAYER],
        })[0];
        const place = result.items.find(
          (item) => item.id === feature?.properties.id,
        );
        if (place) {
          selectPlace(place);
          return;
        }
      }
      setOrigin([event.lngLat.lng, event.lngLat.lat]);
      setPicking(false);
      setSelected(null);
    }
    map.on("click", click);
    return () => {
      map.off("click", click);
    };
  }, [map, open, picking, result]);
  useWalkLayers(map, open, origin, result, category, selected);

  const panel = open && (
    <MapWalkPanel
      origin={origin}
      minutes={minutes}
      mode={mode}
      result={result}
      busy={busy}
      error={error}
      selected={selected}
      picking={picking}
      compact={compact}
      onMinutesChange={setMinutes}
      onModeChange={setMode}
      onPickingChange={setPicking}
      onCompactChange={setCompact}
      onRetry={retry}
      onClose={() => setOpen(false)}
    >
      {result && (
        <MapWalkResults
          result={result}
          places={placesIn(result, category)}
          minutes={minutes}
          mode={mode}
          category={category}
          selected={selected}
          limit={limit}
          onCategoryChange={(next) => {
            setCategory(next);
            resetList();
          }}
          onSelect={selectPlace}
          onLimitChange={setLimit}
        />
      )}
    </MapWalkPanel>
  );
  return { open, setOpen, activate, panel, origin };
}
