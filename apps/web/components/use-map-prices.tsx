"use client";
import { useEffect, useRef, useState } from "react";
import * as maplibre from "maplibre-gl";
import { MapInfoItem } from "./map-info";
import styles from "./map-prices.module.css";

type Kind = "apartment" | "land" | "house";
type Data = GeoJSON.FeatureCollection<GeoJSON.Polygon> & {
  metadata: {
    cellSizeM: number;
    saleCount: number;
    fromDate: string;
    toDate: string;
    generatedAt: string;
    source: { url: string; modifiedAt: string };
  };
};
const names = { apartment: "Dzīvokļi", land: "Zeme", house: "Mājas" };
const palettes = {
  apartment: [250, 750, 1500, 2500],
  land: [2, 10, 30, 70],
  house: [250, 750, 1250, 2000],
};
const colors = ["#edf0be", "#b3d59b", "#60ad9b", "#367e96", "#354b7d"];
const fmt = (value: number) =>
  value.toLocaleString("lv-LV", { maximumFractionDigits: 0 });
const sizeForZoom = (zoom: number) =>
  zoom < 8 ? 20000 : zoom < 11 ? 5000 : 1000;
const layerId = "sale-price-cells";

export function useMapPrices(map: maplibre.Map | null) {
  const [enabled, setEnabled] = useState(false);
  const [kind, setKind] = useState<Kind>("apartment");
  const [restored, setRestored] = useState(false);
  useEffect(() => {
    const value = new URLSearchParams(window.location.search).get("prices");
    if (value && Object.hasOwn(names, value)) {
      setKind(value as Kind);
      setEnabled(true);
    }
    setRestored(true);
  }, []);
  useEffect(() => {
    if (!restored) return;
    const url = new URL(window.location.href);
    if (enabled) url.searchParams.set("prices", kind);
    else url.searchParams.delete("prices");
    window.history.replaceState(null, "", url.pathname + url.search);
  }, [enabled, kind, restored]);
  const [size, setSize] = useState(20000);
  const [data, setData] = useState<Data | null>(null);
  const [status, setStatus] = useState("");
  const [retry, setRetry] = useState(0);
  const popup = useRef<maplibre.Popup | null>(null);
  useEffect(() => {
    if (!map) return;
    const update = () => setSize(sizeForZoom(map.getZoom()));
    update();
    map.on("zoomend", update);
    return () => {
      map.off("zoomend", update);
    };
  }, [map]);
  useEffect(() => {
    setData(null);
    popup.current?.remove();
    if (!enabled) {
      setStatus("");
      return;
    }
    const controller = new AbortController();
    setStatus("Ielādē darījumu cenas…");
    fetch(`/api/v1/map/prices/${kind}/${size}.json`, {
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        return (await response.json()) as Data;
      })
      .then((value) => {
        if (controller.signal.aborted) return;
        setData(value);
        setStatus(
          value.features.length
            ? ""
            : "Šajā mērogā nav pietiekami daudz darījumu.",
        );
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setStatus("Cenu datus neizdevās ielādēt.");
      });
    return () => controller.abort();
  }, [enabled, kind, size, retry]);
  useEffect(() => {
    if (!map) return;
    const remove = () => {
      if (map.getLayer(layerId)) map.removeLayer(layerId);
      if (map.getLayer(layerId + "-border"))
        map.removeLayer(layerId + "-border");
      if (map.getSource(layerId)) map.removeSource(layerId);
    };
    remove();
    if (!enabled || !data) return;
    const breaks = palettes[kind];
    map.addSource(layerId, {
      type: "geojson",
      data,
      attribution:
        `<a href="${data.metadata.source.url}">VZD darījumi</a> · CC BY 4.0`,
    });
    const before = map
      .getStyle()
      .layers?.find((layer) => layer.type === "symbol")?.id;
    map.addLayer(
      {
        id: layerId,
        type: "fill",
        source: layerId,
        paint: {
          "fill-color": [
            "step",
            ["get", "median"],
            colors[0],
            breaks[0],
            colors[1],
            breaks[1],
            colors[2],
            breaks[2],
            colors[3],
            breaks[3],
            colors[4],
          ],
          "fill-opacity": 0.66,
        },
      },
      before,
    );
    map.addLayer(
      {
        id: layerId + "-border",
        type: "line",
        source: layerId,
        paint: {
          "line-color": "#ffffff",
          "line-width": 0.7,
          "line-opacity": 0.5,
        },
      },
      before,
    );
    const click = (event: maplibre.MapMouseEvent) => {
      if (
        (event.originalEvent as MouseEvent & { priceMapSkip?: boolean })
          .priceMapSkip
      )
        return;
      const props = map.queryRenderedFeatures(event.point, {
        layers: [layerId],
      })[0]?.properties;
      if (!props) return;
      popup.current?.remove();
      const body = document.createElement("div");
      body.className = styles.popup;
      const title = document.createElement("strong");
      title.textContent = `${fmt(Number(props.median))} €/m²`;
      const subtitle = document.createElement("span");
      subtitle.textContent = `${names[kind]} · mediāna`;
      const count = document.createElement("p");
      count.textContent = `${fmt(Number(props.count))} darījumi · ${size / 1000} × ${size / 1000} km`;
      const period = document.createElement("small");
      period.textContent = `${props.from} — ${props.to}`;
      body.append(subtitle, title, count, period);
      popup.current = new maplibre.Popup({ maxWidth: "280px" })
        .setLngLat(event.lngLat)
        .setDOMContent(body)
        .addTo(map);
    };
    map.on("click", click);
    return () => {
      map.off("click", click);
      popup.current?.remove();
      remove();
    };
  }, [map, enabled, data, kind, size]);
  const control = (
    <section className="map-layer-group">
      <h3>Darījumu cenas</h3>
      <label className={styles.toggle}>
        <span>Cenu karte · €/m²</span>
        <input
          type="checkbox"
          checked={enabled}
          onChange={(e) => setEnabled(e.target.checked)}
        />
      </label>
      {enabled && (
        <div className={styles.body}>
          <div
            className={styles.tabs}
            role="group"
            aria-label="Cenu kartes īpašuma veids"
          >
            {(Object.keys(names) as Kind[]).map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={kind === value}
                onClick={() => setKind(value)}
              >
                {names[value]}
              </button>
            ))}
          </div>
          {status && (
            <p className="map-caption" role="status">
              {status}
              {status.includes("neizdevās") && (
                <>
                  {" "}
                  <button onClick={() => setRetry((v) => v + 1)}>
                    Mēģināt vēlreiz
                  </button>
                </>
              )}
            </p>
          )}
          {data && (
            <>
              <div className={styles.scale} aria-label="Cenu skala">
                {colors.map((color, index) => (
                  <i
                    key={color}
                    title={
                      index === 0
                        ? `< ${fmt(palettes[kind][0])} €/m²`
                        : index === 4
                          ? `≥ ${fmt(palettes[kind][3])} €/m²`
                          : `${fmt(palettes[kind][index - 1])}–${fmt(palettes[kind][index])} €/m²`
                    }
                    style={{ background: color }}
                  />
                ))}
              </div>
              <div className={styles.labels}>
                <span>&lt; {fmt(palettes[kind][0])}</span>
                <span>€/m²</span>
                <span>≥ {fmt(palettes[kind][3])}</span>
              </div>
              <p className="map-caption">
                {size / 1000} × {size / 1000} km · vismaz 5 darījumi
              </p>
              <p className={styles.period}>
                {data.metadata.fromDate} — {data.metadata.toDate}
              </p>
              <MapInfoItem title="Cenu karte · atlase un aprēķins" order={75}>
                <p>
                  Reģistrētu pirkumu cenas mediāna par pārdoto platību. Tikai
                  pilnas īpašumtiesības un viens objekts; mājām — viena
                  dzīvojamā māja ar vienu zemesgabalu. Dublikāti un pretrunīgi
                  ieraksti izslēgti.
                </p>
                <p>
                  Mājas cena ietver arī zemi, bet €/m² dalītājs ir mājas
                  platība. Zemes darījumi ietver dažādus lietošanas mērķus. Nav
                  konkrēta īpašuma vērtējums.
                </p>
                <p>
                  Šūnas ar mazāk nekā pieciem darījumiem nav iekrāsotas. Krāsa
                  neapraksta katru īpašumu šūnā. Tuvinot mainās šūnu izmērs un
                  izlase.
                </p>
                <p>
                  {fmt(data.metadata.saleCount)} ģeogrāfiski piesaistīti
                  darījumi vietējā kopijā. Avots atjaunots:{" "}
                  {data.metadata.source.modifiedAt?.slice(0, 10)}. Kopija
                  sagatavota: {data.metadata.generatedAt.slice(0, 10)}.
                </p>
                <a
                  href={data.metadata.source.url}
                  target="_blank"
                  rel="noreferrer"
                >
                  VZD · CC BY 4.0 ↗
                </a>
              </MapInfoItem>
            </>
          )}
        </div>
      )}
    </section>
  );
  return control;
}
