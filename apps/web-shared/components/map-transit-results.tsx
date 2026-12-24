import { Fragment } from "react";
import { ArrowUpRight } from "lucide-react";
import type { OverlayInspection } from "@shared/lib/map-overlays";
import MapItemDetail from "./map-item-detail";

export default function MapTransitResults({
  items,
}: {
  items: OverlayInspection["items"];
}) {
  const rows = (values: typeof items) =>
    values.map((item) => {
      const content = (
        <>
          <strong>{item.title}</strong>
          <span>{item.facts.map((fact) => fact.value).join(" · ")}</span>
          <ArrowUpRight size={15} aria-hidden="true" />
        </>
      );
      const row = item.url ? (
        <a
          className="map-transit-result"
          href={item.url}
          target="_blank"
          rel="noreferrer"
          aria-label={`${item.title}. Atvērt kustības sarakstu`}
        >
          {content}
        </a>
      ) : (
        <div className="map-transit-result">{content}</div>
      );
      // A stop's next departures sit under its row, outside the link.
      return item.detail ? (
        <div key={item.id}>
          {row}
          <MapItemDetail detail={item.detail} />
        </div>
      ) : (
        <Fragment key={item.id}>{row}</Fragment>
      );
    });
  return (
    <div className="map-transit-results">
      {rows(items.slice(0, 6))}
      {items.length > 6 && (
        <details>
          <summary>Pārējie maršruti · {items.length - 6}</summary>
          {rows(items.slice(6))}
        </details>
      )}
    </div>
  );
}
