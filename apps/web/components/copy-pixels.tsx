"use client";

import { useEffect, useRef, useState } from "react";

// A mixed two-dimensional hash avoids repeated rows/diagonals in the timing.
function noise(x: number, y: number, salt: number) {
  let value = Math.imul(x + 1, 374761393) ^ Math.imul(y + 1, 668265263) ^ salt;
  value = Math.imul(value ^ (value >>> 13), 1274126177);
  return ((value ^ (value >>> 16)) >>> 0) / 4294967296;
}

/** Crisp, independent pixels travel out from the actual copy-all button. */
export default function CopyPixels() {
  const layer = useRef<HTMLCanvasElement>(null);
  const [finished, setFinished] = useState(false);

  useEffect(() => {
    const canvas = layer.current;
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    if (!canvas || motion.matches) {
      setFinished(true);
      return;
    }
    const context = canvas.getContext("2d");
    if (!context) {
      setFinished(true);
      return;
    }
    const bounds = canvas.getBoundingClientRect();
    const button = canvas.parentElement
      ?.querySelector(".copy-button")
      ?.getBoundingClientRect();
    const origin = {
      x: button ? button.left + button.width / 2 - bounds.left : bounds.width,
      y: button ? button.top + button.height / 2 - bounds.top : 0,
    };
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(bounds.width * ratio);
    canvas.height = Math.round(bounds.height * ratio);
    context.scale(ratio, ratio);
    const reach =
      Math.max(
        ...[0, bounds.width].flatMap((x) =>
          [0, bounds.height].map((y) => Math.hypot(x - origin.x, y - origin.y)),
        ),
      ) || 1;
    const pixels: {
      x: number;
      y: number;
      size: number;
      delay: number;
      duration: number;
      opacity: number;
    }[] = [];
    for (let y = 0; y < bounds.height; y += 12) {
      for (let x = 0; x < bounds.width; x += 12) {
        // Open space between lit cells keeps the wave from becoming a solid band.
        if (noise(x, y, 31) < 0.22) continue;
        pixels.push({
          x,
          y,
          size: 7 + Math.floor(noise(x, y, 71) * 4),
          delay:
            (Math.hypot(x - origin.x, y - origin.y) / reach) * 380 +
            noise(x, y, 113) * 90,
          duration: 110 + noise(x, y, 197) * 70,
          opacity: 0.07 + noise(x, y, 283) * 0.065,
        });
      }
    }
    let frame = 0;
    const start = performance.now();
    const end = Math.max(0, ...pixels.map((p) => p.delay + p.duration));
    function draw(now: number) {
      if (!context || !canvas) return;
      if (motion.matches || now - start >= end) {
        setFinished(true);
        return;
      }
      context.clearRect(0, 0, bounds.width, bounds.height);
      context.fillStyle = "#168254";
      for (const pixel of pixels) {
        const progress = (now - start - pixel.delay) / pixel.duration;
        if (progress <= 0 || progress >= 1) continue;
        context.globalAlpha = pixel.opacity * Math.sin(Math.PI * progress) ** 2;
        context.fillRect(pixel.x, pixel.y, pixel.size, pixel.size);
      }
      frame = requestAnimationFrame(draw);
    }
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, []);

  return finished ? null : (
    <canvas ref={layer} className="copy-pixels" aria-hidden="true" />
  );
}
