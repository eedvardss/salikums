"use client";
import type { RefObject } from "react";
import { ArrowLeftRight } from "lucide-react";

const MIN_SPLIT = 3;
const MAX_SPLIT = 97;
const KEYBOARD_STEP = 2;
const clampSplit = (split: number) =>
  Math.max(MIN_SPLIT, Math.min(MAX_SPLIT, split));

/** The handle between the two compared maps; `split` is the left map's width in %. */
export default function HistoryDivider({
  frame,
  compare,
  split,
  onSplitChange,
  onDraggingChange,
}: {
  frame: RefObject<HTMLElement | null>;
  compare: boolean;
  split: number;
  onSplitChange: (split: number) => void;
  onDraggingChange: (dragging: boolean) => void;
}) {
  function moveTo(clientX: number) {
    const rect = frame.current?.getBoundingClientRect();
    if (rect)
      onSplitChange(clampSplit(((clientX - rect.left) / rect.width) * 100));
  }
  function splitForKey(key: string) {
    if (key === "Home") return MIN_SPLIT;
    if (key === "End") return MAX_SPLIT;
    if (key === "ArrowLeft") return clampSplit(split - KEYBOARD_STEP);
    if (key === "ArrowRight") return clampSplit(split + KEYBOARD_STEP);
    return null;
  }
  return (
    <div
      inert={!compare}
      aria-hidden={!compare}
      className="tm-divider"
      style={{ left: `${compare ? split : 100}%` }}
    >
      <button
        role="slider"
        aria-label="Karšu salīdzinājuma dalījums"
        aria-valuemin={MIN_SPLIT}
        aria-valuemax={MAX_SPLIT}
        aria-valuenow={Math.round(split)}
        onKeyDown={(event) => {
          const next = splitForKey(event.key);
          if (next === null) return;
          event.preventDefault();
          onSplitChange(next);
        }}
        onPointerDown={(event) => {
          onDraggingChange(true);
          event.currentTarget.setPointerCapture(event.pointerId);
          moveTo(event.clientX);
        }}
        onPointerMove={(event) => {
          if (event.currentTarget.hasPointerCapture(event.pointerId))
            moveTo(event.clientX);
        }}
        onPointerUp={(event) => {
          onDraggingChange(false);
          event.currentTarget.releasePointerCapture(event.pointerId);
        }}
        onLostPointerCapture={() => onDraggingChange(false)}
      >
        <ArrowLeftRight size={20} />
      </button>
    </div>
  );
}
