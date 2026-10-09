"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import Select from "./select";
import HistoryTimeline from "./map-history-timeline";
import type { Map as MapLibreMap } from "maplibre-gl";
import { ArrowLeftRight, BookOpen, Info, Minus, Plus, X } from "lucide-react";
import {
  HISTORY_RESOLUTIONS,
  historyTileAt,
  historyTileCorners,
  historyTileSpan,
  toLks,
} from "@/lib/map-history";
import { date as formatDate, plural } from "@/lib/format";
import {
  ARCHIVE_TILE_VERSION,
  ARCHIVES_VERIFIED_AT,
  HISTORIC_MAPS,
  getHistoricMap,
  coversPoint,
  cityCoverageTarget,
  groupByPeriod,
  isLocalMap,
  mapsAt,
  scaleLabel,
  type HistoricMap,
} from "@/lib/map-history-catalog";
import { createTileRetry, recreateSource } from "@/lib/map-retry";
import { photoMapSource } from "@/lib/map-imagery";
import "maplibre-gl/dist/maplibre-gl.css";
import "./map-time-machine.css";
type Side = "left" | "right";
const ARCHIVE_COUNT = HISTORIC_MAPS.filter((m) => m.type === "archive").length;
const PHOTO_COUNT = HISTORIC_MAPS.length - ARCHIVE_COUNT;
const LAST_VERIFIED = ARCHIVES_VERIFIED_AT && formatDate(ARCHIVES_VERIFIED_AT);
export type HistoryCamera = { center: [number, number]; zoom: number };
export default function TimeMachine({
  initialCamera,
  onClose,
  sidebar,
}: {
  initialCamera: HistoryCamera;
  onClose: () => void;
  sidebar: HTMLElement;
}) {
  useEffect(() => {
    const key = (event: KeyboardEvent) => {
      if (
        event.key === "Escape" &&
        !event.defaultPrevented &&
        !(event.target instanceof HTMLInputElement)
      ) {
        onClose();
      }
    };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [onClose]);
  const host = useRef<HTMLDivElement>(null),
    olderHost = useRef<HTMLDivElement>(null),
    newerHost = useRef<HTMLDivElement>(null),
    maps = useRef<[MapLibreMap, MapLibreMap] | null>(null);
  const camera = useRef(initialCamera);
  const [left, setLeft] = useState(() =>
      initialCamera.zoom > 11
        ? (HISTORIC_MAPS.find(
            (m) => isLocalMap(m) && coversPoint(m, initialCamera.center),
          )?.id ?? "first")
        : "91941",
    ),
    [right, setRight] = useState("photo"),
    [split, setSplit] = useState(50),
    [compare, setCompare] = useState(true),
    [dragging, setDragging] = useState(false),
    [info, setInfo] = useState(false),
    [catalog, setCatalog] = useState(false),
    [side, setSide] = useState<Side>("left"),
    [query, setQuery] = useState(""),
    [kind, setKind] = useState("Visas"),
    [nearby, setNearby] = useState(true),
    [center, setCenter] = useState<[number, number]>(camera.current.center),
    [status, setStatus] = useState("Ielādē kartes…"),
    [error, setError] = useState(""),
    [retry, setRetry] = useState(0),
    [ready, setReady] = useState(false);
  const leftMap = getHistoricMap(left)!,
    rightMap = getHistoricMap(right)!;
  const available = useMemo(
    () =>
      HISTORIC_MAPS.filter(
        (m) =>
          (kind === "Visas" || m.kind === kind) &&
          (!nearby || coversPoint(m, center)) &&
          `${m.name} ${m.date} ${m.place} ${m.title ?? ""}`
            .toLocaleLowerCase("lv")
            .includes(query.trim().toLocaleLowerCase("lv")),
      ),
    [center, kind, nearby, query],
  );
  const periods = useMemo(() => groupByPeriod(available), [available]);
  // Only maps that cover this view (and the current choices) are offered.
  const here = useMemo(
    () => mapsAt(center, [left, right]),
    [center, left, right],
  );
  const timeline = useMemo(() => mapsAt(center, [left]), [center, left]);
  function choose(id: string, target: Side = side) {
    const chosen = getHistoricMap(id)!;
    const current = maps.current?.[0];
    if (current) {
      if (chosen.id === "cities") {
        const center = cityCoverageTarget(camera.current.center);
        current.jumpTo({ center, zoom: Math.max(12.5, camera.current.zoom) });
      } else if (
        !coversPoint(chosen, camera.current.center) ||
        (isLocalMap(chosen) && camera.current.zoom < 11)
      ) {
        const fit = current.cameraForBounds(
          [
            [chosen.bounds[0], chosen.bounds[1]],
            [chosen.bounds[2], chosen.bounds[3]],
          ],
          { padding: 45, maxZoom: 14 },
        );
        if (fit) current.jumpTo(fit);
      }
      // Save the target before source changes recreate the two synchronized maps.
      camera.current = {
        center: current.getCenter().toArray(),
        zoom: current.getZoom(),
      };
      setCenter(camera.current.center);
    }
    target === "left" ? setLeft(id) : setRight(id);
    setError("");
  }
  useEffect(() => {
    let disposed = false,
      cleanup = () => {};
    setReady(false);
    setError("");
    setStatus("Ielādē kartes…");
    void import("maplibre-gl")
      .then((lib) => {
        if (disposed || !olderHost.current || !newerHost.current) return;
        lib.setWorkerUrl("/map-worker/maplibre-gl-worker.mjs");
        const style = {
          version: 8 as const,
          sources: {},
          layers: [
            {
              id: "paper",
              type: "background" as const,
              paint: { "background-color": "#e7e9e1" },
            },
          ],
        };
        const options = {
          center: camera.current.center,
          zoom: camera.current.zoom,
          minZoom: Math.min(6, initialCamera.zoom),
          maxZoom: 18,

          attributionControl: false as const,
          dragRotate: false,
          pitchWithRotate: false,
          touchPitch: false,
          renderWorldCopies: false,
        };
        const older = new lib.Map({
            container: olderHost.current,
            style,
            ...options,
          }),
          newer = new lib.Map({
            container: newerHost.current,
            style,
            ...options,
          });
        maps.current = [older, newer];
        let synchronizing = false;
        const sync = (source: MapLibreMap, target: MapLibreMap) => {
          if (synchronizing) return;
          synchronizing = true;
          target.jumpTo({
            center: source.getCenter(),
            zoom: source.getZoom(),
            bearing: 0,
            pitch: 0,
          });
          camera.current = {
            center: source.getCenter().toArray(),
            zoom: source.getZoom(),
          };
          synchronizing = false;
        };
        older.on("move", () => sync(older, newer));
        newer.on("move", () => sync(newer, older));
        older.on("moveend", () => {
          if (!disposed) setCenter(older.getCenter().toArray());
        });
        const retryCleanups: (() => void)[] = [];
        const failedSources = new Map<MapLibreMap, Set<string>>();
        function attach(map: MapLibreMap, selection: HistoricMap) {
          const failed = new Set<string>();
          failedSources.set(map, failed);
          const tileRetry = createTileRetry((id) => {
            if (disposed || !map.getSource(id)) return;
            failed.delete(id);
            recreateSource(map, id);
          });
          retryCleanups.push(() => tileRetry.dispose());
          let tiles = new Set<string>();
          const updateNative = () => {
            if (disposed || !map.isStyleLoaded()) return;
            const b = map.getBounds(),
              c = [
                b.getNorthWest(),
                b.getNorthEast(),
                b.getSouthWest(),
                b.getSouthEast(),
              ].map((p) => toLks(p.lng, p.lat)),
              xs = c.map((p) => p[0]),
              ys = c.map((p) => p[1]);
            const mpp =
                (156543.03392 *
                  Math.cos((map.getCenter().lat * Math.PI) / 180)) /
                2 ** map.getZoom(),
              target = mpp / Math.min(window.devicePixelRatio || 1, 2);
            let level = 0;
            while (
              level < (selection.maxLevel ?? 9) &&
              HISTORY_RESOLUTIONS[level] > target
            )
              level++;
            let span = historyTileSpan(level);
            const range = () => {
              const [left, top] = historyTileAt(
                Math.min(...xs),
                Math.max(...ys),
                span,
              );
              const [right, bottom] = historyTileAt(
                Math.max(...xs),
                Math.min(...ys),
                span,
              );
              return { left, right, top, bottom };
            };
            let box = range();
            while (
              (box.right - box.left + 1) * (box.bottom - box.top + 1) > 32 &&
              level > 0
            ) {
              level--;
              span = historyTileSpan(level);
              box = range();
            }
            const next = new Set<string>();
            for (let row = box.top; row <= box.bottom; row++)
              for (let column = box.left; column <= box.right; column++) {
                const id = `tile-${level}-${row}-${column}`;
                next.add(id);
                if (tiles.has(id)) continue;
                map.addSource(id, {
                  type: "image",
                  url: `/api/map-history/imagery/${selection.id}/${level}/${row}/${column}`,
                  coordinates: historyTileCorners(level, row, column),
                });
                map.addLayer({
                  id,
                  source: id,
                  type: "raster",
                  paint: { "raster-fade-duration": 0 },
                });
              }
            // Keep the previous resolution visible until its replacement is
            // ready. Otherwise every zoom briefly exposes the coverage hatch.
            if ([...next].every((id) => map.isSourceLoaded(id))) {
              for (const id of tiles)
                if (!next.has(id)) {
                  map.removeLayer(id);
                  map.removeSource(id);
                  failed.delete(id);
                }
              tiles = next;
            } else {
              tiles = new Set([...tiles, ...next]);
            }
          };
          map.on("load", () => {
            if (selection.type !== "photo") {
              // An archive's transparent scan edges are missing coverage, not
              // missing requests. Distinguish them from an unloaded blank tile.
              const size = 16,
                data = new Uint8Array(size * size * 4);
              for (let y = 0; y < size; y++)
                for (let x = 0; x < size; x++) {
                  const stripe = (x + y) % size < 2;
                  data.set(
                    stripe ? [207, 212, 203, 255] : [234, 237, 229, 255],
                    (y * size + x) * 4,
                  );
                }
              map.addImage("coverage-gap", { width: size, height: size, data });
              map.setPaintProperty(
                "paper",
                "background-pattern",
                "coverage-gap",
              );
            }
            if (selection.type === "native") {
              updateNative();
              map.on("moveend", updateNative);
              map.on("idle", updateNative);
            } else {
              map.addSource(
                "imagery",
                selection.type === "photo"
                  ? photoMapSource()
                  : {
                      type: "raster",
                      tiles: [
                        `/api/map-history/archive/${selection.id}/{z}/{x}/{y}?v=${ARCHIVE_TILE_VERSION}`,
                      ],
                      tileSize: 512,
                      minzoom: 5,
                      // Beyond the scan's own detail MapLibre overzooms.
                      maxzoom: selection.maxZoom ?? 17,
                      bounds: selection.bounds,
                    },
              );
              map.addLayer({
                id: "imagery",
                source: "imagery",
                type: "raster",
                paint: { "raster-fade-duration": 0 },
              });
            }
            if (!disposed) setReady(true);
          });
          map.on("dataloading", () => {
            if (!disposed) setStatus("Ielādē kartes…");
          });
          map.on("idle", () => {
            if (!disposed && older.loaded() && newer.loaded()) {
              setStatus("");
              if ([...failedSources.values()].every((sources) => !sources.size))
                setError("");
              for (const id of Object.keys(map.getStyle().sources)) {
                if (!failed.has(id)) tileRetry.succeeded(id);
              }
            }
          });
          map.on("error", (event) => {
            const id = (event as { sourceId?: string }).sourceId;
            if (id && map.getSource(id)) {
              failed.add(id);
              tileRetry.report(id);
            }
            if (!disposed) {
              setStatus("");
              setError(
                `${selection.date} · ${selection.name}: attēla fragments nav pieejams.`,
              );
            }
          });
        }
        attach(older, leftMap);
        attach(newer, rightMap);
        newer.addControl(
          new lib.ScaleControl({ unit: "metric" }),
          "bottom-right",
        );
        const resize = new ResizeObserver(() => {
          older.resize();
          newer.resize();
        });
        if (host.current) resize.observe(host.current);
        cleanup = () => {
          resize.disconnect();
          retryCleanups.forEach((dispose) => dispose());
          older.remove();
          newer.remove();
          maps.current = null;
        };
      })
      .catch(() => {
        if (!disposed) setError("Karti neizdevās ielādēt. Mēģini vēlreiz.");
      });
    return () => {
      disposed = true;
      cleanup();
    };
  }, [left, right, retry]);
  useEffect(() => {
    camera.current = initialCamera;
    setCenter(initialCamera.center);
    maps.current?.[0].jumpTo(initialCamera);
  }, [initialCamera]);
  const moveSplit = (x: number) => {
    const rect = host.current?.getBoundingClientRect();
    if (rect)
      setSplit(Math.max(3, Math.min(97, ((x - rect.left) / rect.width) * 100)));
  };
  const options = (target: Side) => (
    <Select
      label={
        target === "left"
          ? compare
            ? "Kreisā karte"
            : "Vēsturiskā karte"
          : "Labā karte"
      }
      value={target === "left" ? left : right}
      onValueChange={(id) => choose(id, target)}
      options={here.map((m) => ({
        value: m.id,
        label: `${m.date} · ${m.name}`,
        triggerLabel: `${m.date} · ${m.name}`,
      }))}
    />
  );
  return (
    <section
      aria-label="Laika mašīna"
      data-dragging={dragging || undefined}
      className={`tm-preview tm-integrated${compare ? "" : " tm-single"}`}
    >
      {createPortal(
        <div className="tm-sidebar-controls">
          <div className="tm-sidebar-heading">
            <h2>Laika mašīna</h2>
            <button
              onClick={onClose}
              aria-label="Atgriezties kartē"
              title="Atgriezties kartē"
            >
              <X size={19} />
            </button>
          </div>
          <div
            className="tm-view-modes"
            data-compare={compare}
            aria-label="Vēstures skats"
          >
            <button aria-pressed={!compare} onClick={() => setCompare(false)}>
              Viena karte
            </button>
            <button aria-pressed={compare} onClick={() => setCompare(true)}>
              Salīdzināt
            </button>
          </div>
          <div className="tm-map-choices" data-compare={compare}>
            <label>
              <span>{compare ? "Kreisā karte" : "Vēsturiskā karte"}</span>
              {options("left")}
            </label>
            <div
              className="tm-comparison-choice"
              data-open={compare}
              inert={!compare}
              aria-hidden={!compare}
            >
              <div>
                <label>
                  <span>Labā karte</span>
                  {options("right")}
                </label>
              </div>
            </div>
          </div>
          <div className="tm-sidebar-actions">
            <button
              aria-expanded={catalog}
              onClick={() => {
                setCatalog(!catalog);
                setInfo(false);
              }}
            >
              <BookOpen size={16} />
              Karšu krājums
            </button>
            <button
              aria-expanded={info}
              onClick={() => {
                setInfo(!info);
                setCatalog(false);
              }}
            >
              <Info size={16} />
              Avoti
            </button>
          </div>
        </div>,
        sidebar,
      )}
      <div className="tm-map" ref={host}>
        <div className="tm-canvas" ref={newerHost} />
        <div
          className="tm-old-clip"
          style={{ clipPath: `inset(0 ${compare ? 100 - split : 0}% 0 0)` }}
        >
          <div className="tm-canvas" ref={olderHost} />
        </div>
        <div className="tm-map-label tm-map-label-left">
          {leftMap.date} · {leftMap.place}
        </div>
        <div aria-hidden={!compare} className="tm-map-label tm-map-label-right">
          {rightMap.date} · {rightMap.place}
        </div>
        {compare && left === right && (
          <div className="tm-same">Abās pusēs izvēlēta viena karte.</div>
        )}
        <div
          inert={!compare}
          aria-hidden={!compare}
          className="tm-divider"
          style={{ left: `${compare ? split : 100}%` }}
        >
          <button
            role="slider"
            aria-label="Karšu salīdzinājuma dalījums"
            aria-valuemin={3}
            aria-valuemax={97}
            aria-valuenow={Math.round(split)}
            onKeyDown={(e) => {
              if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) {
                e.preventDefault();
                setSplit(
                  e.key === "Home"
                    ? 3
                    : e.key === "End"
                      ? 97
                      : Math.max(
                          3,
                          Math.min(
                            97,
                            split + (e.key === "ArrowLeft" ? -2 : 2),
                          ),
                        ),
                );
              }
            }}
            onPointerDown={(e) => {
              setDragging(true);
              e.currentTarget.setPointerCapture(e.pointerId);
              moveSplit(e.clientX);
            }}
            onPointerMove={(e) => {
              if (e.currentTarget.hasPointerCapture(e.pointerId))
                moveSplit(e.clientX);
            }}
            onPointerUp={(e) => {
              setDragging(false);
              e.currentTarget.releasePointerCapture(e.pointerId);
            }}
            onLostPointerCapture={() => setDragging(false)}
          >
            <ArrowLeftRight size={20} />
          </button>
        </div>
        <div className="tm-zoom">
          <button
            disabled={!ready}
            aria-label="Pietuvināt"
            onClick={() => maps.current?.[0].zoomIn()}
          >
            <Plus size={19} />
          </button>
          <button
            disabled={!ready}
            aria-label="Attālināt"
            onClick={() => maps.current?.[0].zoomOut()}
          >
            <Minus size={19} />
          </button>
        </div>
        {status && !error && (
          <div className="tm-status" role="status">
            {status}
          </div>
        )}
        {error && (
          <div className="tm-error" role="alert">
            {error}
            <button onClick={() => setRetry((v) => v + 1)}>Atkārtot</button>
          </div>
        )}
        {catalog &&
          createPortal(
            <aside className="tm-catalog">
              <div className="tm-catalog-heading">
                <h2>Karšu krājums</h2>
                <button
                  aria-label="Aizvērt karšu krājumu"
                  onClick={() => setCatalog(false)}
                >
                  <X size={17} />
                </button>
              </div>
              {compare && (
                <div className="tm-sides">
                  <button
                    aria-pressed={side === "left"}
                    onClick={() => setSide("left")}
                  >
                    Kreisajai pusei
                  </button>
                  <button
                    aria-pressed={side === "right"}
                    onClick={() => setSide("right")}
                  >
                    Labajai pusei
                  </button>
                </div>
              )}
              <input
                aria-label="Meklēt karti"
                placeholder="Pilsēta, gads vai kartes nosaukums"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
              <div className="tm-filters">
                <Select
                  label="Kartes veids"
                  value={kind}
                  onValueChange={setKind}
                  options={[
                    { value: "Visas", label: "Visas kartes" },
                    { value: "Karte", label: "Vēsturiskās kartes" },
                    { value: "Ortofoto", label: "Ortofoto" },
                  ]}
                />
                <label>
                  <input
                    type="checkbox"
                    checked={nearby}
                    onChange={(e) => setNearby(e.target.checked)}
                  />
                  Šajā vietā
                </label>
              </div>
              <div className="tm-catalog-list">
                {periods.map((period) => (
                  <section
                    key={period.id}
                    className="tm-period"
                    aria-labelledby={`tm-period-${period.id}`}
                  >
                    <h3 id={`tm-period-${period.id}`}>
                      {period.label}
                      <span>{period.maps.length}</span>
                    </h3>
                    {period.maps.map((m) => {
                      const scale = scaleLabel(m.scale);
                      return (
                        <button
                          key={m.id}
                          aria-pressed={
                            (compare && side === "right" ? right : left) ===
                            m.id
                          }
                          title={m.title}
                          onClick={() => choose(m.id, compare ? side : "left")}
                        >
                          <span className="tm-row-date">{m.date}</span>
                          <span>
                            <strong>{m.name}</strong>
                            <small>
                              {m.place}
                              {scale ? ` · ${scale}` : ""} · {m.provider}
                              {m.id === "cities" ? " · daļējs pārklājums" : ""}
                            </small>
                          </span>
                        </button>
                      );
                    })}
                  </section>
                ))}
                {!available.length && (
                  <p>Šai atlasei nav kartes. Maini filtru vai vietu.</p>
                )}
              </div>
              <div className="tm-catalog-foot" aria-live="polite">
                {available.length} {plural(available.length, "karte", "kartes")}
                {nearby ? " šajā vietā" : ""} · pārklājums atšķiras pēc vietas.
              </div>
            </aside>,
            sidebar,
          )}
        {info &&
          createPortal(
            <aside className="tm-sources">
              <h2>Avoti un pārklājums</h2>
              {(compare ? [leftMap, rightMap] : [leftMap]).map((m, i) => (
                <section key={i}>
                  <b>
                    {i ? "Labā" : "Kreisā"}: {m.date} · {m.name}
                  </b>
                  {m.title && (
                    <p className="tm-source-title">
                      Avota nosaukums: {m.title}
                      {m.type === "archive"
                        ? ` · Mērogs: ${scaleLabel(m.scale) ?? "nav norādīts"}`
                        : ""}
                    </p>
                  )}
                  <p>{m.coverage}</p>
                  <a href={m.source} target="_blank" rel="noreferrer">
                    {m.provider} · avota ieraksts
                  </a>
                  <p>
                    {m.rights}
                    {m.access ? `. ${m.access}.` : ""}
                  </p>
                </section>
              ))}
              <p>
                Kvadrātiekavas gados saglabā avota datējuma nenoteiktību. Plāna
                izdošanas gads nav visu tajā attēloto objektu datums. Ortofoto
                cikls nav precīzs katra fragmenta uzņemšanas datums.
              </p>
              <details>
                <summary>Izpētītās kolekcijas</summary>
                <p>
                  {ARCHIVE_COUNT} LNB ģeoreferencētās kartes un {PHOTO_COUNT}{" "}
                  LĢIA ortofoto kolekcijas. Katras LNB kartes ierakstā
                  pārbaudīts tīmekļa pieejamības un autortiesību statuss, un tās
                  WMS atbild ar attēlu (pārbaudīts{" "}
                  {LAST_VERIFIED ?? "nav zināms"}).
                </p>
                <p>
                  LĢIA 2010–2011 un 2013–2015 ir atvērti lejupielādei; to
                  publicētajiem WMS vajadzīga autorizācija. Tie šeit vēl nav
                  pieslēgti. GEO RĪGA papildu kolekcijas izpētītas, bet nav
                  pieslēgtas bez pārbaudītiem katras kolekcijas nosacījumiem.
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
            </aside>,
            sidebar,
          )}
        <div className="tm-bottom">
          <span
            className={
              leftMap.type !== "photo" || (compare && rightMap.type !== "photo")
                ? "tm-gap-legend"
                : undefined
            }
          >
            {leftMap.type !== "photo" || (compare && rightMap.type !== "photo")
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
          {[leftMap, rightMap].some((m) => m.rights === "CC BY 4.0") && (
            <a
              href="https://creativecommons.org/licenses/by/4.0/"
              target="_blank"
              rel="noreferrer"
            >
              CC BY 4.0
            </a>
          )}
        </div>
      </div>
      <HistoryTimeline
        maps={timeline}
        selected={left}
        onSelect={(id) => choose(id, "left")}
      />
    </section>
  );
}
