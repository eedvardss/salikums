"use client";
import { useMemo, useState } from "react";
import { X } from "lucide-react";
import { plural } from "../lib/format";
import {
  HISTORIC_MAPS,
  coversPoint,
  groupByPeriod,
  scaleLabel,
  type HistoricMap,
} from "../lib/map-history-catalog";
import type { HistorySide } from "./map-history-controls-props";
import Select from "./select";
import { HistorySideSwitch } from "@design/map-switches";

const ALL_KINDS = "Visas";
const KIND_OPTIONS = [
  { value: ALL_KINDS, label: "Visas kartes" },
  { value: "Karte", label: "Vēsturiskās kartes" },
  { value: "Ortofoto", label: "Ortofoto" },
];

/** Catalogue filters, held by the time machine so they survive closing the panel. */
export function useHistoryCatalog(center: [number, number]) {
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState(ALL_KINDS);
  const [nearby, setNearby] = useState(true);
  const maps = useMemo(
    () =>
      HISTORIC_MAPS.filter(
        (map) =>
          (kind === ALL_KINDS || map.kind === kind) &&
          (!nearby || coversPoint(map, center)) &&
          `${map.name} ${map.date} ${map.place} ${map.title ?? ""}`
            .toLocaleLowerCase("lv")
            .includes(query.trim().toLocaleLowerCase("lv")),
      ),
    [center, kind, nearby, query],
  );
  const periods = useMemo(() => groupByPeriod(maps), [maps]);
  return {
    query,
    setQuery,
    kind,
    setKind,
    nearby,
    setNearby,
    count: maps.length,
    periods,
  };
}

function CatalogRow({
  map,
  selected,
  onChoose,
}: {
  map: HistoricMap;
  selected: boolean;
  onChoose: () => void;
}) {
  const scale = scaleLabel(map.scale);
  return (
    <button aria-pressed={selected} title={map.title} onClick={onChoose}>
      <span className="tm-row-date">{map.date}</span>
      <span>
        <strong>{map.name}</strong>
        <small>
          {map.place}
          {scale ? ` · ${scale}` : ""} · {map.provider}
          {map.id === "cities" ? " · daļējs pārklājums" : ""}
        </small>
      </span>
    </button>
  );
}

/** Every historic map, filtered and grouped by period, to pick for one side. */
export default function HistoryCatalogPanel({
  catalog,
  compare,
  side,
  selected,
  onSideChange,
  onChoose,
  onClose,
}: {
  catalog: ReturnType<typeof useHistoryCatalog>;
  compare: boolean;
  /** The side a click fills while comparing. */
  side: HistorySide;
  selected: string;
  onSideChange: (side: HistorySide) => void;
  onChoose: (id: string) => void;
  onClose: () => void;
}) {
  const { count, nearby } = catalog;
  return (
    <section className="tm-catalog" aria-label="Karšu krājums">
      <div className="tm-catalog-heading">
        <h3>Karšu krājums</h3>
        <button
          type="button"
          className="tm-catalog-close"
          aria-label="Aizvērt karšu krājumu"
          onClick={onClose}
        >
          <X size={18} aria-hidden="true" />
        </button>
      </div>
      {compare && (
        <HistorySideSwitch
          label="Kurai pusei izvēlas karti"
          value={side}
          options={[
            { value: "left", label: "Kreisajai pusei" },
            { value: "right", label: "Labajai pusei" },
          ]}
          onChange={onSideChange}
        />
      )}
      <div className="field tm-search">
        <input
          type="search"
          aria-label="Meklēt karti"
          placeholder="Pilsēta, gads vai kartes nosaukums"
          value={catalog.query}
          onChange={(event) => catalog.setQuery(event.target.value)}
        />
      </div>
      <div className="tm-filters">
        <Select
          label="Kartes veids"
          value={catalog.kind}
          onValueChange={catalog.setKind}
          options={KIND_OPTIONS}
        />
        <label>
          <input
            type="checkbox"
            checked={nearby}
            onChange={(event) => catalog.setNearby(event.target.checked)}
          />
          Šajā vietā
        </label>
      </div>
      <div className="tm-catalog-list">
        {catalog.periods.map((period) => (
          <section
            key={period.id}
            className="tm-period"
            aria-labelledby={`tm-period-${period.id}`}
          >
            <h4 id={`tm-period-${period.id}`}>
              {period.label}
              <span>{period.maps.length}</span>
            </h4>
            {period.maps.map((map) => (
              <CatalogRow
                key={map.id}
                map={map}
                selected={map.id === selected}
                onChoose={() => onChoose(map.id)}
              />
            ))}
          </section>
        ))}
        {!count && <p>Šai atlasei nav kartes. Maini filtru vai vietu.</p>}
      </div>
      <div className="tm-catalog-foot" aria-live="polite">
        {count} {plural(count, "karte", "kartes")}
        {nearby ? " šajā vietā" : ""} · pārklājums atšķiras pēc vietas.
      </div>
    </section>
  );
}
