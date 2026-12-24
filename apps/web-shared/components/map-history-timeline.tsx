"use client";
import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import type { HistoricMap } from "@shared/lib/map-history-catalog";

export default function HistoryTimeline({
  maps,
  selected,
  onSelect,
}: {
  maps: HistoricMap[];
  selected: string;
  onSelect: (id: string) => void;
}) {
  const track = useRef<HTMLDivElement>(null);
  const [edges, setEdges] = useState({ start: true, end: true });
  const ids = maps.map((map) => map.id).join(",");
  function updateEdges() {
    const el = track.current;
    if (el)
      setEdges({
        start: el.scrollLeft < 2,
        end: el.scrollLeft + el.clientWidth >= el.scrollWidth - 2,
      });
  }
  function revealSelected() {
    const el = track.current;
    const active = el?.querySelector<HTMLElement>('[aria-pressed="true"]');
    if (!el || !active) return;
    // Only scroll this strip; scrollIntoView can move the entire map page.
    const offset =
      active.getBoundingClientRect().left - el.getBoundingClientRect().left;
    el.scrollTo({
      left: el.scrollLeft + offset - (el.clientWidth - active.offsetWidth) / 2,
    });
    updateEdges();
  }
  useEffect(() => {
    const el = track.current;
    if (!el) return;
    const resize = new ResizeObserver(revealSelected);
    resize.observe(el);
    revealSelected();
    return () => resize.disconnect();
  }, [ids]);
  useEffect(revealSelected, [selected, ids]);
  function scroll(direction: number) {
    const el = track.current;
    el?.scrollBy({
      left: direction * el.clientWidth * 0.7,
      behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches
        ? "instant"
        : "smooth",
    });
  }
  return (
    <nav className="tm-timeline" aria-label="Vēsturiskās kartes šajā vietā">
      <button
        className="tm-timeline-arrow"
        aria-label="Rādīt agrākus gadus"
        disabled={edges.start}
        onClick={() => scroll(-1)}
      >
        <ChevronLeft size={18} />
      </button>
      <div className="tm-timeline-track" ref={track} onScroll={updateEdges}>
        {maps.map((map) => (
          <button
            className="tm-timeline-year"
            key={map.id}
            aria-pressed={map.id === selected}
            aria-label={`${map.date} · ${map.name}`}
            title={`${map.date} · ${map.name}`}
            onClick={() => onSelect(map.id)}
          >
            <span>{map.date}</span>
            <i aria-hidden="true" />
          </button>
        ))}
      </div>
      <button
        className="tm-timeline-arrow"
        aria-label="Rādīt vēlākus gadus"
        disabled={edges.end}
        onClick={() => scroll(1)}
      >
        <ChevronRight size={18} />
      </button>
    </nav>
  );
}
