"use client";
import { useEffect, useRef, useState } from "react";
import type {
  Map as MapLibreMap,
  GeoJSONSource,
  MapMouseEvent,
  ExpressionSpecification,
} from "maplibre-gl";
import {
  Footprints,
  Car,
  MapPin,
  Map as MapIcon,
  List,
  X,
  ArrowUpRight,
} from "lucide-react";
import { MapInfoProvider, MapInfoItem, MapInfoFooter } from "./map-info";
import styles from "./map-walk.module.css";
import { MapTravelControls } from "./map-travel-controls";

type Position = [number, number];
type Place = {
  id: string;
  category: string;
  title: string;
  minutes: number;
  coordinates: Position;
  route: Position[];
  url: string;
  connectorMeters: number;
};
type Result = {
  origin: Position;
  snapped: Position;
  connectorMeters: number;
  minutes: number;
  speedKmh: number;
  items: Place[];
  counts: Record<string, number>;
  limited: boolean;
  source: { updatedAt: string; licence: string; url: string };
  network: GeoJSON.Feature;
};
const empty: GeoJSON.FeatureCollection = {
  type: "FeatureCollection",
  features: [],
};
const categories = {
  grocery: "Pārtika",
  pharmacy: "Aptiekas",
  education: "Izglītība",
  park: "Parki un rotaļas",
  cafe: "Kafejnīcas",
  transport: "Pieturas",
};
const colors = {
  grocery: "#db9440",
  pharmacy: "#3d9c8d",
  education: "#7973b9",
  park: "#569650",
  cafe: "#b97456",
  transport: "#397fad",
};
const cache = new Map<string, Result>();

export function useMapWalk(map: MapLibreMap | null) {
  const [initial] = useState(() => {
    if (typeof window === "undefined") return null;
    const value = new URLSearchParams(window.location.search)
      .get("walk")
      ?.split(",")
      .map(Number);
    return value?.length === 2 &&
      value.every(Number.isFinite) &&
      value[0] >= 20.8 &&
      value[0] <= 28.3 &&
      value[1] >= 55.6 &&
      value[1] <= 58.2
      ? (value as Position)
      : null;
  });
  const [minutes, setMinutes] = useState(() => {
    const value =
      typeof window !== "undefined"
        ? Number(
            new URLSearchParams(window.location.search).get("minutes") || 15,
          )
        : 15;
    return Number.isFinite(value)
      ? Math.max(5, Math.min(30, Math.round(value)))
      : 15;
  });
  const [mode, setMode] = useState<"foot" | "car">(() =>
    typeof window !== "undefined" &&
    new URLSearchParams(window.location.search).get("travel") === "car"
      ? "car"
      : "foot",
  );
  const [open, setOpen] = useState(!!initial);
  const [origin, setOrigin] = useState<Position | null>(initial);
  const [result, setResult] = useState<Result | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [picking, setPicking] = useState(false);
  const [category, setCategory] = useState("");
  const [selected, setSelected] = useState<Place | null>(null);
  const [limit, setLimit] = useState(10);
  const [compact, setCompact] = useState(false);
  const active = useRef(open);
  active.current = open;
  const originRef = useRef(origin);
  originRef.current = origin;
  useEffect(() => {
    const url = new URL(window.location.href);
    if (open && origin)
      url.searchParams.set("walk", origin.map((v) => v.toFixed(5)).join(","));
    else url.searchParams.delete("walk");
    if (open) {
      url.searchParams.set("minutes", String(minutes));
      url.searchParams.set("travel", mode);
    } else {
      url.searchParams.delete("minutes");
      url.searchParams.delete("travel");
    }
    window.history.replaceState(null, "", url.pathname + url.search);
  }, [open, origin, minutes, mode]);
  const [attempt, setAttempt] = useState(0);

  function activate(at?: Position) {
    setOpen(true);
    if (at) {
      setOrigin(at);
      setPicking(false);
    } else if (!origin) setPicking(true);
  }
  useEffect(() => {
    if (!map) return;
    for (const id of [
      "walk-network",
      "walk-places",
      "walk-route",
      "walk-origin",
    ])
      if (!map.getSource(id))
        map.addSource(id, {
          type: "geojson",
          data: empty,
          attribution:
            '<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors · ODbL</a>',
        });
    if (!map.getLayer("walk-network")) {
      map.addLayer({
        id: "walk-network",
        type: "line",
        source: "walk-network",
        layout: {
          visibility: "none",
          "line-cap": "round",
          "line-join": "round",
        },
        paint: {
          "line-color": "#56a38d",
          "line-width": [
            "interpolate",
            ["linear"],
            ["zoom"],
            10,
            1,
            14,
            2,
            17,
            4,
          ],
          "line-opacity": 0.6,
        },
      });
      map.addLayer({
        id: "walk-route",
        type: "line",
        source: "walk-route",
        layout: {
          visibility: "none",
          "line-cap": "round",
          "line-join": "round",
        },
        paint: { "line-color": "#006dd4", "line-width": 5 },
      });
      map.addLayer({
        id: "walk-places",
        type: "circle",
        source: "walk-places",
        layout: { visibility: "none" },
        paint: {
          "circle-radius": 5,
          "circle-color": [
            "match",
            ["get", "category"],
            ...Object.entries(colors).flatMap(([key, color]) => [key, color]),
            "#777",
          ] as unknown as ExpressionSpecification,
          "circle-stroke-color": "#fff",
          "circle-stroke-width": 1.5,
        },
      });
      map.addLayer({
        id: "walk-origin",
        type: "circle",
        source: "walk-origin",
        layout: { visibility: "none" },
        paint: {
          "circle-radius": 7,
          "circle-color": "#006dd4",
          "circle-stroke-color": "#fff",
          "circle-stroke-width": 3,
        },
      });
    }
  }, [map]);
  function selectPlace(item: Place) {
    const mobile = window.matchMedia("(max-width: 800px)").matches;
    setSelected(item);
    if (mobile) setCompact(true);
    map?.fitBounds(
      [
        [
          Math.min(...item.route.map((p) => p[0])),
          Math.min(...item.route.map((p) => p[1])),
        ],
        [
          Math.max(...item.route.map((p) => p[0])),
          Math.max(...item.route.map((p) => p[1])),
        ],
      ],
      {
        padding: mobile
          ? {
              top: Math.min(320, map.getContainer().clientHeight / 2),
              bottom: 48,
              left: 24,
              right: 24,
            }
          : 60,
        maxZoom: 16,
        duration: 400,
      },
    );
  }
  useEffect(() => {
    if (!map || !open) return;
    function click(event: MapMouseEvent) {
      (
        event.originalEvent as MouseEvent & { priceMapSkip?: boolean }
      ).priceMapSkip = true;
      if (!picking && result) {
        const feature = map!.queryRenderedFeatures(event.point, {
          layers: ["walk-places"],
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
  useEffect(() => {
    if (!origin || !open) return;
    const controller = new AbortController();
    let live = true;
    const key = `${origin.map((v) => v.toFixed(5)).join(",")}:${minutes}:${mode}`;
    setError("");
    setSelected(null);
    setLimit(10);
    const previous = cache.get(key);
    if (previous) {
      setResult(previous);
      setBusy(false);
      return;
    }
    setBusy(true);
    setResult(null);
    const timer = window.setTimeout(() => {
      void (async () => {
        try {
          const response = await fetch(
            `/api/v1/map/walk?lng=${origin[0]}&lat=${origin[1]}&minutes=${minutes}&mode=${mode}`,
            { signal: controller.signal },
          );
          const body = await response.json();
          if (!response.ok)
            throw new Error(
              typeof body.detail === "string"
                ? body.detail
                : "Aprēķins neizdevās.",
            );
          if (!Array.isArray(body.items) || !body.network)
            throw new Error("Aprēķins neizdevās.");
          if (cache.size >= 32) cache.delete(cache.keys().next().value!);
          cache.set(key, body);
          if (live) setResult(body);
        } catch (e) {
          if (live)
            setError(e instanceof Error ? e.message : "Aprēķins neizdevās.");
        } finally {
          if (live) setBusy(false);
        }
      })();
    }, 250);
    return () => {
      window.clearTimeout(timer);
      live = false;
      controller.abort();
    };
  }, [origin, open, attempt, minutes, mode]);
  useEffect(() => {
    if (!map?.getLayer("walk-network")) return;
    for (const id of [
      "walk-network",
      "walk-places",
      "walk-route",
      "walk-origin",
    ])
      map.setLayoutProperty(id, "visibility", open ? "visible" : "none");
  }, [map, open]);
  useEffect(() => {
    if (!map?.getSource("walk-network")) return;
    (map.getSource("walk-network") as GeoJSONSource).setData(
      result
        ? { type: "FeatureCollection", features: [result.network] }
        : empty,
    );
    (map.getSource("walk-origin") as GeoJSONSource).setData(
      origin
        ? {
            type: "FeatureCollection",
            features: [
              {
                type: "Feature",
                properties: {},
                geometry: { type: "Point", coordinates: origin },
              },
            ],
          }
        : empty,
    );
  }, [map, result, origin]);
  useEffect(() => {
    if (!map?.getSource("walk-places")) return;
    (map.getSource("walk-places") as GeoJSONSource).setData({
      type: "FeatureCollection",
      features: (result?.items ?? [])
        .filter((item) => !category || item.category === category)
        .map((item) => ({
          type: "Feature",
          properties: { id: item.id, category: item.category },
          geometry: { type: "Point", coordinates: item.coordinates },
        })),
    });
  }, [map, result, category]);
  useEffect(() => {
    if (!map?.getSource("walk-route")) return;
    (map.getSource("walk-route") as GeoJSONSource).setData(
      selected
        ? {
            type: "FeatureCollection",
            features: [
              {
                type: "Feature",
                properties: {},
                geometry: { type: "LineString", coordinates: selected.route },
              },
            ],
          }
        : empty,
    );
  }, [map, selected]);
  const items = (result?.items ?? []).filter(
    (item) => !category || item.category === category,
  );
  const panel = open && (
    <MapInfoProvider>
      <section
        className={`map-detail-panel ${styles.panel} ${compact && result ? styles.compact : ""}`}
        aria-label="15 min"
      >
        <header className={styles.header}>
          <h2>
            {mode === "foot" ? <Footprints size={21} /> : <Car size={21} />}
            15 min
          </h2>
          <div className={styles.actions}>
            {result && (
              <button
                className={styles.mapToggle}
                aria-label={compact ? "Rādīt vietu sarakstu" : "Rādīt karti"}
                title={compact ? "Rādīt vietu sarakstu" : "Rādīt karti"}
                aria-expanded={!compact}
                onClick={() => setCompact(!compact)}
              >
                {compact ? <List size={18} /> : <MapIcon size={18} />}
              </button>
            )}
            <button
              aria-label="Aizvērt 15 minūšu skatu"
              onClick={() => setOpen(false)}
            >
              <X size={18} />
            </button>
          </div>
        </header>
        <MapTravelControls
          minutes={minutes}
          mode={mode}
          onMinutesChange={setMinutes}
          onModeChange={setMode}
        />
        <div className={styles.origin}>
          <button aria-pressed={picking} onClick={() => setPicking(!picking)}>
            <MapPin size={15} />
            {picking ? "Atzīmē sākumu kartē" : "Mainīt sākumpunktu"}
          </button>
          {result && (
            <span>{mode === "foot" ? "~4,8 km/h" : "Bez sastrēgumiem"}</span>
          )}
        </div>
        {result && (
          <div className={styles.compactSummary}>
            <strong>{selected?.title ?? `Vietas ${minutes} minūtēs`}</strong>
            <span>
              {selected
                ? `~${Math.max(1, Math.ceil(selected.minutes))} min`
                : Object.values(result.counts).reduce((a, b) => a + b, 0)}
            </span>
          </div>
        )}
        <div className={styles.body}>
          {!origin && (
            <p className="map-caption">
              Izvēlies vietu kartē vai vispirms sameklē adresi.
            </p>
          )}
          {busy && <p role="status">Aprēķina sasniedzamos ceļus un vietas…</p>}
          {error && (
            <div role="alert">
              <p>{error}</p>
              <button
                className="map-source-link"
                onClick={() => setAttempt(attempt + 1)}
              >
                Mēģināt vēlreiz
              </button>
            </div>
          )}
          {result && (
            <>
              <div
                className={styles.categories}
                aria-label="Sasniedzamo vietu veids"
              >
                <button
                  aria-pressed={!category}
                  onClick={() => {
                    setCategory("");
                    setSelected(null);
                    setLimit(10);
                  }}
                >
                  Visas{" "}
                  <b>
                    {Object.values(result.counts).reduce((a, b) => a + b, 0)}
                  </b>
                </button>
                {Object.entries(categories).map(([key, label]) => (
                  <button
                    key={key}
                    aria-pressed={category === key}
                    onClick={() => {
                      setCategory(key);
                      setSelected(null);
                      setLimit(10);
                    }}
                  >
                    <i
                      style={{ background: colors[key as keyof typeof colors] }}
                    />
                    {label} <b>{result.counts[key] ?? 0}</b>
                  </button>
                ))}
              </div>
              <p className={styles.networkNote}>
                Zaļie ceļi — sasniedzami {minutes} minūtēs. Izvēlies vietu, lai
                redzētu ceļu līdz tai.
              </p>
              {!items.length && (
                <p className="map-caption">
                  Šajā kategorijā nav kartētu vietu {minutes} minūtēs.
                </p>
              )}
              <div className={styles.results}>
                {items.slice(0, limit).map((item) => (
                  <button
                    key={item.id}
                    aria-pressed={selected?.id === item.id}
                    onClick={() => selectPlace(item)}
                  >
                    <span>
                      <strong>{item.title}</strong>
                      <small>
                        {categories[item.category as keyof typeof categories]}
                      </small>
                    </span>
                    <b>~{Math.max(1, Math.ceil(item.minutes))} min</b>
                  </button>
                ))}
              </div>
              {items.length > limit && (
                <button
                  className="map-source-link"
                  onClick={() => setLimit(limit + 20)}
                >
                  Rādīt vēl {Math.min(20, items.length - limit)}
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
              <MapInfoItem title="15 min · maršruts un precizitāte" order={20}>
                <p>
                  {mode === "car" ? (
                    "Aprēķins pa OpenStreetMap autoceļu tīklu, ņemot vērā ceļu veidu, norādīto ātrumu un vienvirziena ielas. Bez satiksmes, luksoforu, pagriezienu aizliegumu un stāvvietas meklēšanas modelēšanas. Pēdējais posms līdz vietai — kājām."
                  ) : (
                    <>
                      Aprēķins pa vietējo OpenStreetMap gājēju ceļu tīklu ar
                      ātrumu 4,8 km/h; kāpnes lēnāk. Izslēgti kā gājējiem
                      aizliegti vai privāti atzīmētie ceļi. Pārvietošanās
                      ierobežojumi, luksofori, reljefs un vietu darba laiks
                      pilnībā netiek modelēti.
                    </>
                  )}
                </p>
                <p>
                  Sākumpunkta piesaiste ceļam: {result.connectorMeters} m.
                  Piesaiste līdz vietas kartētajam punktam ir aptuvena; ieeja
                  var būt citur. Nav garantēta pieejamība cilvēkiem ar kustību
                  traucējumiem. Nekartētas vietas sarakstā neparādās.
                </p>
                <p>
                  Dati: {result.source.updatedAt?.slice(0, 10)} ·{" "}
                  {result.source.licence}
                </p>
                <a href={result.source.url} target="_blank" rel="noreferrer">
                  OpenStreetMap / Geofabrik ↗
                </a>
              </MapInfoItem>
            </>
          )}
          {result && <MapInfoFooter />}
        </div>
      </section>
    </MapInfoProvider>
  );
  return { open, setOpen, activate, panel, active, originRef };
}
