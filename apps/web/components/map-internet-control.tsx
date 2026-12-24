import { useEffect, useState } from "react";
import { Gauge } from "lucide-react";
import { MapInfoItem } from "@shared/components/map-info";
import styles from "./map-internet-control.module.css";

const bands = [
  ["#64748b", "<2"],
  ["#d73027", "2–10"],
  ["#ef8a23", "10–30"],
  ["#e6bf30", "30–100"],
  ["#1b9e89", "100–300"],
  ["#2878cb", "300–1000"],
  ["#7b3fb4", "≥1000"],
];
export default function MapInternetControl({
  layers,
  onChange,
}: {
  layers: Partial<Record<string, boolean>>;
  onChange: (layers: Partial<Record<string, boolean>>) => void;
}) {
  const selected = !!layers.internetCoverage;
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    async function refresh() {
      try {
        const response = await fetch("/api/v1/map/internet/manifest", {
          cache: "no-store",
          signal: controller.signal,
        });
        if (response.ok)
          setReady(
            !!(await response.json()).gridOverviewReady?.internetCoverage,
          );
      } catch {
        /* Do not enable an unavailable national grid. */
      }
    }
    void refresh();
    const timer = ready ? undefined : setInterval(refresh, 30000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [ready]);
  return (
    <div className="map-layer-option">
      <label>
        <input
          type="checkbox"
          checked={selected}
          disabled={!ready && !selected}
          onChange={(event) =>
            onChange({
              ...layers,
              internetCoverage: event.target.checked,
              internetFixed: false,
              internetMobile: false,
              internetSlowOnly: event.target.checked && layers.internetSlowOnly,
            })
          }
        />
        <Gauge className="map-layer-icon" size={18} />
        <span className="map-layer-name">Interneta ātrums</span>
      </label>
      {!ready && (
        <p className="map-caption">Sagatavo visas Latvijas pārskatu…</p>
      )}
      {selected && (
        <div className={styles.legend}>
          <div className={styles.focus} aria-label="Ātrumu izcelšana">
            <button
              aria-pressed={!layers.internetSlowOnly}
              onClick={() => onChange({ ...layers, internetSlowOnly: false })}
            >
              Visi ātrumi
            </button>
            <button
              aria-pressed={!!layers.internetSlowOnly}
              onClick={() => onChange({ ...layers, internetSlowOnly: true })}
            >
              Zem 100 Mb/s
            </button>
          </div>
          <div className={styles.heading}>
            Lejupielāde <span>Mb/s</span>
          </div>
          <div className={styles.bands}>
            {bands.map(([colour, label]) => (
              <div key={label}>
                <i
                  style={{
                    background: colour,
                    opacity:
                      layers.internetSlowOnly &&
                      bands.findIndex((band) => band[0] === colour) >= 4
                        ? 0.25
                        : 1,
                  }}
                />
                <span>{label}</span>
              </div>
            ))}
          </div>
          <p>Publicētais maksimālais ātrums · 100 m režģis</p>
          <p className={styles.empty}>
            {layers.internetSlowOnly
              ? "Pelēks — ≥100 Mb/s. Bez krāsas — nav datu."
              : "Bez krāsas — nav režģa datu"}
          </p>
          <MapInfoItem title="Interneta ātrums · ko rāda krāsas" order={30}>
            <p>
              Platjoslas kartes vietējā režģa ātrumu klases. Katras šūnas krāsa
              rāda publicēto maksimālo lejupielādes ātrumu, nevis mērītu vidējo
              ātrumu vai konkrētas ēkas garantētu pieslēgumu.
            </p>
            <p>
              Tālumā saglabātas vietējās šūnas; pašvaldību maksimumi netiek
              izmantoti. Fiksētie un mobilie pieslēgumi šajā skatā ir apvienoti.
              Avots nenorāda vienotu datu pārskata datumu.
            </p>
            <a
              href="https://www.platjoslaskarte.lv/"
              target="_blank"
              rel="noreferrer"
            >
              Platjoslas karte · pārbaudīt adresi ↗
            </a>
          </MapInfoItem>
        </div>
      )}
    </div>
  );
}
