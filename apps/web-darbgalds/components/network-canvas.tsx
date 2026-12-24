/**
 * The scrollable, draggable graph canvas. Its stage is drawn at layout size
 * and scaled by `zoom`; the extent around it gives the scrollbars that size.
 */
import type { ReactNode, RefObject } from "react";
import styles from "./network.module.css";
import { useDragPan } from "@shared/components/use-drag-pan";

export default function NetworkCanvas({
  canvasRef,
  loading,
  width,
  height,
  zoom,
  onZoomIn,
  onZoomOut,
  children,
}: {
  canvasRef: RefObject<HTMLDivElement | null>;
  loading: boolean;
  width: number;
  height: number;
  zoom: number;
  onZoomIn: () => void;
  onZoomOut: () => void;
  children: ReactNode;
}) {
  const pan = useDragPan();
  return (
    <div
      ref={canvasRef}
      className={styles.canvas}
      role="region"
      aria-busy={loading}
      tabIndex={0}
      aria-label="Ritināma uzņēmumu dalības shēma"
      {...pan}
      onKeyDown={(e) => {
        if (e.target !== e.currentTarget) return;
        if (e.key === "+" || e.key === "=") {
          e.preventDefault();
          onZoomIn();
        }
        if (e.key === "-") {
          e.preventDefault();
          onZoomOut();
        }
      }}
    >
      <div
        className={styles.extent}
        style={{ width: width * zoom, height: height * zoom }}
      >
        <div
          className={styles.stage}
          style={{ width, height, transform: `scale(${zoom})` }}
        >
          {children}
        </div>
      </div>
    </div>
  );
}
