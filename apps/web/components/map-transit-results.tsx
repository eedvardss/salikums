import { ArrowUpRight } from "lucide-react";
import type { OverlayInspection } from "@/lib/map-overlays";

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
      return item.url ? (
        <a
          key={item.id}
          className="map-transit-result"
          href={item.url}
          target="_blank"
          rel="noreferrer"
          aria-label={`${item.title}. Atvērt kustības sarakstu`}
        >
          {content}
        </a>
      ) : (
        <div key={item.id} className="map-transit-result">
          {content}
        </div>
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
